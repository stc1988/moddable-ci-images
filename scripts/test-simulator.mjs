import { execFileSync, spawn } from "node:child_process";
import { mkdirSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import { createInterface } from "node:readline";

const sdk = process.env.MODDABLE;
const project = process.cwd();
const simulator = join(sdk, "build/bin/lin/release/mcsim");
const application = join(sdk, "build/bin/lin/mc/debug/test262/mc.so");
const debuggerScript = join(sdk, "tools/xsbug-log/xsbug-log.js");

execFileSync("mcconfig", ["-d", "-m", "-p", "sim", "-t", "build"], { stdio: "inherit" });
mkdirSync(join(process.env.XDG_CONFIG_HOME || join(homedir(), ".config"), "tech.moddable.mcsim"), {
  recursive: true,
});

const debuggerProcess = spawn("timeout", [
  "--kill-after=5s", "90s", "xvfb-run", "-a", "node", debuggerScript, simulator, application,
], {
  env: { ...process.env, XSBUG_PROJECT: project, XSBUG_HOST: "localhost", XSBUG_PORT: "5002", XSBUG_LOG_PORT: "5002" },
  stdio: ["pipe", "pipe", "inherit"],
});
const output = createInterface({ input: debuggerProcess.stdout });

let started = false;
let passed = false;
let finished = false;

output.on("line", (line) => {
  console.log(line);
  if (!started && line.includes("xsdb listening on port")) {
    started = true;
    debuggerProcess.stdin.write("test xs/built-ins/Math\n");
  }
  const summary = line.match(/xs\/built-ins\/Math: (\d+) tests, FAIL (\d+), PASS (\d+), SKIP (\d+)/);
  if (!finished && summary) {
    finished = true;
    const [, total, failures, successes, skips] = summary.map(Number);
    passed = successes > 0 && failures === 0 && skips === 0 && successes === total;
    debuggerProcess.stdin.end("quit\n");
  }
});

debuggerProcess.stdin.on("error", (error) => {
  if (error.code !== "EPIPE") console.error(error);
});
debuggerProcess.on("error", console.error);
debuggerProcess.on("close", (code) => {
  if (code === 124 || code === 137) {
    console.error("Timed out waiting for the simulator test run to finish");
  }
  if (code !== 0 || !passed) {
    console.error("Simulator did not complete the Math suite with every test passing");
    process.exitCode = 1;
  }
});
