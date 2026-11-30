const express = require("express");
const { prisma } = require("../db");

const router = express.Router();

router.post("/refunds", async (req, res) => {
  const refund = await prisma.refund.create({ data: { paymentId: req.body.paymentId } });
  res.status(201).json(refund);
});

module.exports = router;
