import { spawn } from "node:child_process";
import { createInterface } from "node:readline";

const debuggerProcess = spawn("timeout", ["--kill-after=5s", "150s", "xvfb-run", "-a", "mcconfig", "-dl", "-m", "-p", "sim"], {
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
