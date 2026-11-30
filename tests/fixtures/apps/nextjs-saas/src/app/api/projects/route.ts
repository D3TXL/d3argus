import { auth } from "@/auth";
import { prisma } from "@/lib/db";

export async function GET() {
  const session = await auth();
  const projects = await prisma.project.findMany({ where: { ownerId: session!.user!.id } });
  return Response.json(projects);
}

export async function POST(req: Request) {
  const session = await auth();
  const { name } = await req.json();
  const project = await prisma.project.create({ data: { name, ownerId: session!.user!.id } });
  return Response.json(project, { status: 201 });
}
