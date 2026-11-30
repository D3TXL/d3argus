const jwt = require("jsonwebtoken");
const https = require("https");

function verify(token, key) {
  // ruleid: d3a-js-jwt-none-algorithm
  jwt.verify(token, key, { algorithms: ["HS256", "none"] });
  // ok: d3a-js-jwt-none-algorithm
  jwt.verify(token, key, { algorithms: ["RS256"] });
}

// ruleid: d3a-js-tls-verification-disabled
process.env.NODE_TLS_REJECT_UNAUTHORIZED = "0";

// ruleid: d3a-js-tls-verification-disabled
const agent = new https.Agent({ keepAlive: true, rejectUnauthorized: false });

// ok: d3a-js-tls-verification-disabled
const safeAgent = new https.Agent({ keepAlive: true });

module.exports = { verify, agent, safeAgent };
