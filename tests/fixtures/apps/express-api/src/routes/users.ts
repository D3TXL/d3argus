import { Router } from "express";
import { prisma } from "../db";
import { requireRole } from "../middleware/auth";

const router = Router();

router.get("/me", async (req, res) => {
  const me = await prisma.user.findUnique({ where: { id: req.session.userId } });
  res.json(me);
});

router.get("/:id", async (req, res) => {
  const user = await prisma.user.findUnique({ where: { id: req.params.id } });
  res.json(user);
});

router.patch("/:id/role", requireRole("admin"), async (req, res) => {
  const user = await prisma.user.update({ where: { id: req.params.id }, data: { role: req.body.role } });
  res.json(user);
});

export default router;
