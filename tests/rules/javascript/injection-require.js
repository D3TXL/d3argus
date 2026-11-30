const child = require("child_process");

function run(userInput) {
  // ruleid: d3a-js-child-process-injection
  child.exec("git log " + userInput);
  // ok: d3a-js-child-process-injection
  child.exec("git status");
  // ok: d3a-js-child-process-injection
  /a(b)/.exec(userInput);
}

module.exports = { run };
