import { auth } from "@/auth";
import { prisma } from "@/lib/db";

type Params = { params: Promise<{ id: string }> };

export async function GET(_req: Request, { params }: Params) {
  const session = await auth();
  if (!session) return new Response(null, { status: 401 });
  const { id } = await params;
  const project = await prisma.project.findUnique({ where: { id } });
  return Response.json(project);
}

export async function DELETE(_req: Request, { params }: Params) {
  const session = await auth();
  if (!session) return new Response(null, { status: 401 });
  const { id } = await params;
  await prisma.project.delete({ where: { id, ownerId: session.user!.id } });
  return new Response(null, { status: 204 });
}
