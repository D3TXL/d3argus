import express, { Router } from "express";
import Stripe from "stripe";
import { prisma } from "../db";

const stripe = new Stripe(process.env.STRIPE_SECRET_KEY ?? "");

export const webhooks = Router();

webhooks.post("/stripe", express.raw({ type: "application/json" }), async (req, res) => {
  const signature = req.header("stripe-signature") ?? "";
  const event = stripe.webhooks.constructEvent(req.body, signature, process.env.STRIPE_WEBHOOK_SECRET ?? "");
  if (event.type === "invoice.paid") {
    await prisma.invoice.update({ where: { id: event.data.object.id }, data: { paid: true } });
  }
  res.sendStatus(200);
});

webhooks.post("/mailer", async (req, res) => {
  await prisma.emailEvent.create({ data: { payload: req.body } });
  res.sendStatus(204);
});
