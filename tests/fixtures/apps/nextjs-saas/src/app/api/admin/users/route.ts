import { prisma } from "@/lib/db";

export async function GET() {
  const users = await prisma.user.findMany({ select: { id: true, email: true, role: true } });
  return Response.json(users);
}
