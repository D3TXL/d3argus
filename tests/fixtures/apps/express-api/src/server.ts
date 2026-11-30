import express from "express";
import helmet from "helmet";
import session from "express-session";
import { requireAuth } from "./middleware/auth";
import usersRouter from "./routes/users";
import { webhooks } from "./routes/webhooks";

const billingRouter = require("./routes/billing");

const app = express();
app.use(helmet());
app.use(session({ secret: process.env.SESSION_SECRET ?? "", resave: false, saveUninitialized: false }));
app.use(express.json());

app.get("/health", (_req, res) => {
  res.json({ ok: true });
});

app.use("/webhooks", webhooks);
app.use("/api/users", requireAuth, usersRouter);
app.use("/api/billing", billingRouter);

app.listen(3000);
