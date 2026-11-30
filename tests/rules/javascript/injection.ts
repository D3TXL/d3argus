import * as cp from "child_process";

export function handlers(req: any, prisma: any, el: any, name: string) {
  // ruleid: d3a-js-eval
  eval(req.body.code);
  // ok: d3a-js-eval
  eval("1 + 1");
  // ruleid: d3a-js-eval
  const f = new Function("a", req.query.body);

  // ruleid: d3a-js-child-process-injection
  cp.exec(`convert ${req.query.file} out.png`);
  // ruleid: d3a-js-child-process-injection
  cp.execSync("ls " + name);
  // ok: d3a-js-child-process-injection
  cp.execFile("convert", [name, "out.png"]);

  // ruleid: d3a-js-prisma-raw-unsafe
  prisma.$queryRawUnsafe(`SELECT * FROM "User" WHERE email = '${req.body.email}'`);
  // ruleid: d3a-js-prisma-raw-unsafe
  prisma.$executeRawUnsafe("DELETE FROM t WHERE id = " + req.params.id);
  // ok: d3a-js-prisma-raw-unsafe
  prisma.$queryRawUnsafe("SELECT * FROM \"User\" WHERE id = $1", req.params.id);
  // ok: d3a-js-prisma-raw-unsafe
  prisma.$queryRaw`SELECT * FROM "User" WHERE id = ${req.params.id}`;

  // ruleid: d3a-js-dangerous-html
  el.innerHTML = req.body.comment;
  // ok: d3a-js-dangerous-html
  el.innerHTML = "<b>static</b>";
  return f;
}
