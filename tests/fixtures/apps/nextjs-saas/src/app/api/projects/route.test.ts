import { GET } from "./route";

test("lists projects", async () => {
  expect(await GET()).toBeDefined();
});
