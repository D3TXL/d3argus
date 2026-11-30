import express from "express";

const app = express();
app.get("/only-in-tests", (_req, res) => res.end());
