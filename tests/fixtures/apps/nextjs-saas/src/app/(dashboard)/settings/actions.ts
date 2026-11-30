"use server";

import { auth } from "@/auth";
import { prisma } from "@/lib/db";

export async function updateProfile(name: string) {
  const session = await auth();
  if (!session) throw new Error("unauthorized");
  await prisma.user.update({ where: { id: session.user!.id }, data: { name } });
}

export async function deleteAccount(id: string) {
  await prisma.user.delete({ where: { id } });
}
