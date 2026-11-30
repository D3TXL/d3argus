import { prisma } from "@/lib/db";

export async function POST(req: Request) {
  const event = await req.json();
  await prisma.deployment.create({ data: { ref: event.ref, status: "queued" } });
  return new Response(null, { status: 202 });
}
