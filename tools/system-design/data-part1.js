/* ==========================================================================
   System Design Scenario Playbooks — Part 1 (Chapters 1–3, Questions 1–30)
   Reference Stack: AWS · React · Node.js · Python · MySQL (+ Redis & SQS)
   ========================================================================== */

window.SD_CHAPTERS = [
  {
    id: 1,
    range: "Q1–Q10",
    title: "Load Balancing Core & Routing Algorithms",
    subtitle: "Traffic distribution, active/passive health checks, capacity weighting, session affinity, L4 vs L7, and API Gateways.",
    color: "brand"
  },
  {
    id: 2,
    range: "Q11–Q20",
    title: "High Availability, Fault Tolerance & Disaster Recovery",
    subtitle: "Redundant load balancers, split-brain & dependency failures, payment crash safety, Multi-AZ, and Multi-Region DR.",
    color: "danger"
  },
  {
    id: 3,
    range: "Q21–Q30",
    title: "High-Throughput Scaling, Spikes & Bottleneck Forensics",
    subtitle: "100k RPS scaling, flash-sale spikes, C10M connections, hot endpoints, latency debugging, backpressure, and pre-warming.",
    color: "warn"
  },
  {
    id: 4,
    range: "Q31–Q40",
    title: "Zero-Downtime Deployments, L7 Routing & Lifecycle",
    subtitle: "Canary & blue-green rollouts, path/host/geo routing, WebSockets, TLS termination, tenant isolation, and connection draining.",
    color: "ok"
  },
  {
    id: 5,
    range: "Q41–Q50",
    title: "Distributed State, Resilience Patterns & Enterprise HA",
    subtitle: "Idempotency keys, Redis carts, circuit breakers & bulkheads, cache stampedes, RDS Proxy pooling, and banking architecture.",
    color: "python"
  },
  {
    id: 6,
    range: "Q51–Q60",
    title: "AWS Production Architecture Playbook",
    subtitle: "ALB, Auto Scaling Groups, Multi-AZ subnets, Listener Rules, AWS WAF, Route 53, CloudWatch, and CloudFront global edge.",
    color: "aws"
  }
];

window.SD_QUESTIONS_PART1 = [
  {
    id: 1,
    chapter: 1,
    q: "You have 3 backend servers. How would you distribute incoming traffic between them?",
    concept: "Load balancing",
    layer: "ALB / NLB",
    stacks: ["AWS", "Node.js", "React"],
    simPreset: "round-robin",
    tldr: "Place a reverse-proxy Load Balancer (such as an AWS Application Load Balancer) in front of the 3 backend servers inside a Target Group. Clients resolve DNS to the load balancer's public VIPs, and the load balancer forwards requests across healthy targets using Round Robin or Least Outstanding Requests.",
    flow: "React Browser ──HTTPS──▶ [ AWS ALB (Public Subnets) ] ──HTTP:3000──▶ [ Node-1 | Node-2 | Node-3 (Private Subnets) ]",
    howItWorks: [
      "Single entry point: DNS (Route 53) points api.example.com to the AWS ALB, never directly to individual EC2 IPs.",
      "Network isolation: All 3 Node.js servers live in private subnets with Security Groups accepting port 3000 ONLY from the ALB Security Group.",
      "Stateless parity: Keep the 3 servers stateless (store sessions in Redis, files in S3, relational data in RDS MySQL) so any instance can serve any request.",
      "Default distribution: Start with Round Robin when requests have uniform cost, or Least Outstanding Requests when response times vary."
    ],
    stackExample: {
      title: "AWS CLI / Terraform-style Target Group + Node.js Server ID header",
      code: `// Node.js (Express) — return instance metadata in internal debug headers
import express from "express";
import os from "os";

const app = express();
app.get("/api/catalog", async (req, res) => {
  res.setHeader("X-Served-By", os.hostname()); // e.g., ip-10-0-11-42 (AZ-a)
  res.json({ items: ["Keyboard", "Monitor"], instance: os.hostname() });
});
app.listen(3000);`
    },
    pitfalls: "Never use client-side DNS Round Robin alone as your primary load balancer: browsers and OS resolvers cache DNS TTLs aggressively and cannot immediately stop sending traffic to a dead server IP.",
    rubric: ["Put LB in public subnet & backends in private subnet", "Keep backends stateless", "Explain Round Robin vs Least Connections + health checks"]
  },
  {
    id: 2,
    chapter: 1,
    q: "One backend server crashes. How will the load balancer handle incoming requests?",
    concept: "Health checks",
    layer: "ALB / NLB",
    stacks: ["AWS", "Node.js", "Python"],
    simPreset: "server-crash",
    tldr: "The load balancer runs periodic active health probes (e.g., GET /healthz every 5s) and monitors passive connection errors. Once a crashed server fails N consecutive probes (unhealthy threshold = 2), the LB marks it OutOfService and routes 100% of traffic to the remaining 2 healthy servers.",
    flow: "ALB Probe ──GET /healthz──▶ Node-2 (Connection Refused x2) ──▶ Marked UNHEALTHY ──▶ 100% traffic to Node-1 & Node-3",
    howItWorks: [
      "Active health checks: ALB pings /healthz every 5 seconds with a 3-second timeout. Two consecutive failures (~10s window) evict the target.",
      "Passive health checks (outlier detection): Proxies like Envoy/NGINX immediately eject a host on consecutive 502/503/TCP reset errors without waiting for the next timer tick.",
      "In-flight requests: Any TCP request actively mid-flight on the crashed server when the OS dies gets a 502 Bad Gateway; the React client retries idempotent GETs automatically.",
      "Self-healing: Pairing ALB health checks with an AWS Auto Scaling Group (ELB health check type) automatically terminates and replaces the crashed EC2 instance."
    ],
    stackExample: {
      title: "Node.js fast liveness endpoint + React idempotent GET retry",
      code: `// Node.js — lightweight /healthz (checks event loop responsiveness, <2ms)
app.get("/healthz", (req, res) => {
  res.status(200).json({ status: "ok", uptime: process.uptime() });
});

// React — retry idempotent GET once on 502/503 during crash window
async function fetchWithRetry(url, attempts = 2) {
  for (let i = 0; i < attempts; i++) {
    const res = await fetch(url);
    if (res.status !== 502 && res.status !== 503) return res.json();
    await new Promise((r) => setTimeout(r, 150 * (i + 1)));
  }
  throw new Error("Upstream temporarily unavailable");
}`
    },
    pitfalls: "There is always a detection gap (Interval × UnhealthyThreshold, e.g., 5s × 2 = 10s) where 1/3 of requests may still hit the dead node unless passive outlier ejection or idempotent retries are configured.",
    rubric: ["Active probes (interval, timeout, unhealthy threshold)", "What happens to in-flight requests (502 + idempotent retry)", "Auto-replacement via Auto Scaling Group"]
  },
  {
    id: 3,
    chapter: 1,
    q: "One server is slower than the others. Should the load balancer continue sending requests to it?",
    concept: "Health monitoring",
    layer: "ALB / NLB",
    stacks: ["AWS", "Python", "Node.js"],
    simPreset: "slow-server",
    tldr: "It should reduce—not blindly send equal—traffic to the slow server, and eject it entirely if latency breaches your SLO. Switching from Round Robin to Least Outstanding Requests naturally throttles traffic to the slow server because its active request count stays elevated.",
    flow: "Node-1 (15ms, 2 active) ← gets next req | Node-3 (450ms GC/noisy CPU, 28 active) ← skipped by Least Connections",
    howItWorks: [
      "Gray failure problem: A degraded server (high GC pause, noisy neighbor, disk throttling, slow Python GIL thread) still returns HTTP 200 on /healthz, fooling naive Round Robin.",
      "Adaptive routing: AWS ALB's Least Outstanding Requests (LOR) or Envoy EWMA (Exponentially Weighted Moving Average latency) automatically shifts load away from slow servers.",
      "Strict health-check timeout: Set /healthz timeout tight (e.g., 2s) so a severely stalled event loop fails health checks and is removed for investigation.",
      "Slow-start warm-up: When the server recovers or restarts, enable ALB slow-start (e.g., 30–60s linear ramp) so cold caches/JIT aren't overwhelmed immediately."
    ],
    stackExample: {
      title: "Python FastAPI — event-loop lag self-check inside readiness probe",
      code: `import time, asyncio
from fastapi import FastAPI, Response

app = FastAPI()

@app.get("/readyz")
async def readiness(response: Response):
    t0 = time.perf_counter()
    await asyncio.sleep(0)  # measure asyncio loop scheduling delay
    loop_lag_ms = (time.perf_counter() - t0) * 1000
    if loop_lag_ms > 150:   # degraded worker: shed traffic before full hang
        response.status_code = 503
        return {"status": "degraded", "loop_lag_ms": round(loop_lag_ms, 1)}
    return {"status": "ready", "loop_lag_ms": round(loop_lag_ms, 2)}`
    },
    pitfalls: "If you immediately kill every slightly slower server without capping max ejection percentage (e.g., Envoy max_ejection_percent = 33%), a database slowdown that makes ALL servers slow will cause the LB to eject your entire fleet!",
    rubric: ["Identify 'gray failure' (returns 200 OK but high latency)", "Use Least Outstanding Requests / latency-aware LB", "Cap max ejection % to avoid cascading fleet blackout"]
  },
  {
    id: 4,
    chapter: 1,
    q: "You have servers with different processing capacities. How would you distribute traffic?",
    concept: "Weighted load balancing",
    layer: "ALB / NLB",
    stacks: ["AWS", "NGINX", "Python"],
    simPreset: "weighted",
    tldr: "Use Weighted Round Robin or Weighted Least Connections, assigning weights proportional to each server's compute capacity (e.g., 2 vCPU = weight 1, 4 vCPU = weight 2, 8 vCPU = weight 4) so CPU utilization stays balanced across heterogeneous hardware.",
    flow: "Traffic (7 reqs) ──▶ [ Node-A 8 vCPU (w=4): 4 reqs ] | [ Node-B 4 vCPU (w=2): 2 reqs ] | [ Node-C 2 vCPU (w=1): 1 req ]",
    howItWorks: [
      "Static capacity weights: During instance migration (e.g., mixed c6i.large and c7g.2xlarge Graviton instances), assign static weights matching benchmarked RPS capacity.",
      "AWS implementation: Group homogeneous instance sizes into separate Target Groups and use ALB Weighted Target Groups (e.g., TG-2xlarge weight 70, TG-large weight 30).",
      "Dynamic feedback (Weighted Least Connections): Divide active connections by weight (active_conns / weight) and pick the lowest ratio, handling both capacity differences AND variable query cost.",
      "Smooth interleaved scheduling: NGINX uses smooth weighted round-robin so weight=4 doesn't dump 4 burst requests in a row on one box (it interleaves A, B, A, C, A, B, A)."
    ],
    stackExample: {
      title: "NGINX Smooth Weighted Upstream + AWS ALB Weighted Forward Rule",
      code: `# NGINX upstream across mixed EC2 instance sizes
upstream api_Mixed_Fleet {
    server 10.0.1.10:3000 weight=4 max_fails=2 fail_timeout=10s; # c7g.2xlarge (8 vCPU)
    server 10.0.2.11:3000 weight=2 max_fails=2 fail_timeout=10s; # c7g.xlarge  (4 vCPU)
    server 10.0.3.12:3000 weight=1 max_fails=2 fail_timeout=10s; # c7g.large   (2 vCPU)
    keepalive 64;
}`
    },
    pitfalls: "vCPU count isn't always linear with throughput! A Python ML inference worker may be RAM-bandwidth or GPU bound rather than CPU bound—always derive weights from load-test RPS at target P95 latency.",
    rubric: ["Assign weights proportional to benchmarked capacity", "Mention smooth interleaving vs bursty grouping", "Combine weights with Least Connections for variable workloads"]
  },
  {
    id: 5,
    chapter: 1,
    q: "A user sends multiple requests. How can you distribute them across multiple servers?",
    concept: "Round Robin",
    layer: "ALB / NLB",
    stacks: ["AWS", "Node.js", "React"],
    simPreset: "round-robin",
    tldr: "With Round Robin load balancing at Layer 7, the load balancer cycles sequentially through healthy servers (S1 → S2 → S3 → S1) per HTTP request—even when those requests arrive multiplexed over a single HTTP/2 connection from the same user's browser.",
    flow: "User Browser (HTTP/2 multiplexed req 1,2,3) ──▶ ALB L7 demux ──▶ Req 1 → S1 | Req 2 → S2 | Req 3 → S3",
    howItWorks: [
      "L7 request-level multiplexing: A React dashboard load often fires 6 parallel API calls (/me, /orders, /notifications) over one TLS HTTP/2 connection to the ALB.",
      "Demultiplexing at ALB: The ALB terminates HTTP/2 and dispatches each individual HTTP request across different HTTP/1.1 keep-alive connections in the backend pool via Round Robin.",
      "Parallel speedup: All 3 Node.js servers work concurrently on that single user's page data, cutting wall-clock page load time.",
      "Prerequisite: Authentication must use stateless JWTs or shared Redis sessions so S1, S2, and S3 all recognize the user identically."
    ],
    stackExample: {
      title: "React parallel fetch fanning out across 3 stateless Node.js instances",
      code: `// React — 3 concurrent requests over 1 HTTP/2 connection hit S1, S2, S3 in parallel
const [profile, orders, alerts] = await Promise.all([
  fetch("/api/profile", { headers: { Authorization: \`Bearer \${jwt}\` } }).then(r => r.json()),
  fetch("/api/orders",  { headers: { Authorization: \`Bearer \${jwt}\` } }).then(r => r.json()),
  fetch("/api/alerts",  { headers: { Authorization: \`Bearer \${jwt}\` } }).then(r => r.json()),
]);`
    },
    pitfalls: "Crucial L4 vs L7 nuance! If you used a Layer 4 TCP load balancer (NLB) instead of an L7 ALB, all HTTP requests inside the user's single TCP keep-alive / HTTP/2 connection would stay pinned to ONE server!",
    rubric: ["Explain cyclic S1 → S2 → S3 sequence", "Distinguish L7 per-HTTP-request distribution vs L4 per-TCP-connection pinning", "Stateless auth (JWT/Redis) prerequisite"]
  },
  {
    id: 6,
    chapter: 1,
    q: "How would you distribute traffic based on the number of active connections?",
    concept: "Least Connections",
    layer: "ALB / NLB",
    stacks: ["AWS", "Python", "MySQL"],
    simPreset: "least-conn",
    tldr: "Configure Least Connections (called Least Outstanding Requests on AWS ALB). The load balancer tracks the real-time gauge of in-flight requests per backend target and routes each new arrival to the healthy target with the smallest active queue.",
    flow: "New Request ──▶ ALB checks active in-flight: [ S1: 14 busy | S2: 3 busy | S3: 9 busy ] ──▶ Routes to S2",
    howItWorks: [
      "Why Round Robin fails on mixed workloads: Suppose every 3rd request runs a heavy 2-second MySQL aggregation or Python PDF report while others take 10ms. Round Robin can stack all heavy requests onto Server 3.",
      "Real-time queue awareness: The LB increments `active_count[target]` when forwarding a request and decrements it as soon as the response completes (or errors).",
      "Power of Two Choices (P2C): Distributed load balancers (multiple ALB nodes) often sample 2 random targets and pick the one with fewer active requests—avoiding global lock contention and herd synchronization.",
      "Enable in AWS: Set Target Group attribute `load_balancing.algorithm.type = least_outstanding_requests`."
    ],
    stackExample: {
      title: "AWS CLI — switch ALB Target Group from Round Robin to Least Outstanding Requests",
      code: `aws elbv2 modify-target-group-attributes \\
  --target-group-arn arn:aws:elasticloadbalancing:us-east-1:123456789012:targetgroup/node-api-tg/9a8b7c \\
  --attributes Key=load_balancing.algorithm.type,Value=least_outstanding_requests`
    },
    pitfalls: "Watch out for the 'fast-failing server trap': if Server 2 has a broken DB credential and immediately returns HTTP 500 in 1ms, its active connection count stays near 0—so Least Connections will vacuum 90% of traffic into the broken server unless 5xx outlier detection is enabled!",
    rubric: ["Explain in-flight counter increment/decrement", "When it beats Round Robin (high variance request duration)", "Warn about fast-failing 500 server attracting all traffic"]
  },
  {
    id: 7,
    chapter: 1,
    q: "Your application uses server-side sessions. What happens if subsequent requests reach different servers?",
    concept: "Session persistence",
    layer: "State & MySQL",
    stacks: ["Node.js", "Redis", "AWS"],
    simPreset: "sticky-failover",
    tldr: "If sessions are stored solely in local Node.js/Python process RAM, hitting a different server results in a cache miss—logging the user out, losing CSRF state, or emptying their cart. Solve it temporarily with ALB Sticky Sessions (cookies) and permanently by externalizing sessions to Amazon ElastiCache (Redis).",
    flow: "Login → S1 (RAM session) ──▶ Next click → S2 (RAM empty → 401 Logged Out!)  ✓ Fix: S1/S2/S3 ──▶ Shared ElastiCache Redis",
    howItWorks: [
      "Failure symptom: User logs in on Server 1 (`req.session.userId = 42` stored in S1's `MemoryStore`), gets `connect.sid` cookie, clicks 'Checkout', Round Robin sends them to Server 2, and S2 returns `401 Unauthorized`.",
      "Tactical workaround (Sticky Sessions): ALB sets `AWSALB` cookie (duration-based or app-cookie) pinning that browser to S1. Downsides: uneven hot spots and total session loss if S1 crashes or scales in.",
      "Strategic architecture: Keep backends 100% stateless—store short-lived identity in signed HttpOnly JWTs or store server-side session payloads in Multi-AZ ElastiCache Redis with TTL.",
      "Sub-millisecond overhead: Redis session lookup inside the same VPC AZ adds ~0.4–0.8ms while unlocking fearless autoscaling."
    ],
    stackExample: {
      title: "Node.js Express — replacing MemoryStore with ElastiCache Redis",
      code: `import session from "express-session";
import { RedisStore } from "connect-redis";
import { createClient } from "redis";

const redisClient = createClient({ url: process.env.REDIS_TLS_URL });
await redisClient.connect();

app.use(session({
  store: new RedisStore({ client: redisClient, prefix: "sess:", ttl: 3600 }),
  secret: process.env.SESSION_SECRET,
  resave: false,
  saveUninitialized: false,
  cookie: { httpOnly: true, secure: true, sameSite: "lax" }
}));`
    },
    pitfalls: "Never rely on IP-hash stickiness for mobile or corporate users: thousands of users behind one carrier NAT (CGNAT) or corporate VPN share one public IP and will overload a single backend server.",
    rubric: ["Explain why local RAM loses session (401/cart loss)", "Contrast ALB cookie stickiness vs externalized Redis/JWT", "Note NAT hot-spotting & crash loss with sticky sessions"]
  },
  {
    id: 8,
    chapter: 1,
    q: "What is the difference between Layer 4 and Layer 7 load balancing?",
    concept: "Network layers",
    layer: "ALB / NLB",
    stacks: ["AWS", "NGINX", "Node.js"],
    simPreset: "round-robin",
    tldr: "Layer 4 (Transport — AWS NLB) routes TCP/UDP packets using only IP addresses and ports without decrypting or parsing payloads, achieving millions of RPS at ultra-low (~100µs) latency. Layer 7 (Application — AWS ALB) terminates TLS, parses HTTP headers/URLs/cookies, and enables smart microservice routing, WAF, and request-level multiplexing.",
    flow: "L4 (AWS NLB): TCP/UDP 5-tuple ──▶ raw stream passthrough  |  L7 (AWS ALB): Terminate TLS ──▶ Parse HTTP Path/Host/Headers ──▶ Route",
    howItWorks: [
      "Layer 4 (OSI Transport, AWS NLB / IPVS): Sees source/dest IP, port, protocol. Forwards packets via flow-hash. Supports arbitrary TCP/UDP protocols (MySQL, MQTT, gaming UDP, TLS passthrough) and preserves client source IP natively.",
      "Layer 7 (OSI Application, AWS ALB / Envoy / NGINX): Terminates client TCP + TLS connection, reads HTTP method, URI (`/api/payments` vs `/api/search`), `Host` header, cookies, and gRPC metadata, then opens pooled backend connections.",
      "Multiplexing difference: L4 balances per TCP connection; L7 balances per individual HTTP/1.1 or HTTP/2 request.",
      "Security & observability: Only L7 can attach AWS WAF rules (SQLi/XSS inspection), inject `X-Forwarded-For` / trace headers, or return custom HTTP 503 JSON responses."
    ],
    stackExample: {
      title: "Choosing AWS NLB (L4) vs AWS ALB (L7) in one Hybrid Architecture",
      code: `# Production rule of thumb on AWS:
# 1. React Web + REST/GraphQL APIs  ──▶ AWS ALB (L7): WAF, /api/v1/* path routing, OIDC auth
# 2. Custom TCP / IoT MQTT / Static Elastic IPs for B2B firewall allowlisting ──▶ AWS NLB (L4)
# 3. Both needed? NLB (Static EIPs, L4) ──forwards to──▶ ALB (WAF + L7 Path Routing) ──▶ Node/Python`
    },
    pitfalls: "Don't put an L7 ALB in front of non-HTTP binary protocols (like raw MySQL 3306 or custom TCP) — ALB speaks only HTTP/1.1, HTTP/2, gRPC, and WebSockets.",
    rubric: ["OSI layer data visible (IP+port vs URL/header/cookie)", "Latency & throughput trade-off (NLB ultra-low latency vs ALB smart routing/WAF)", "Connection-level vs HTTP request-level balancing"]
  },
  {
    id: 9,
    chapter: 1,
    q: "When would you use a hardware load balancer versus a software load balancer?",
    concept: "LB architecture",
    layer: "ALB / NLB",
    stacks: ["AWS", "NGINX"],
    simPreset: "round-robin",
    tldr: "Use software/cloud-managed load balancers (AWS ALB/NLB, Envoy, NGINX, HAProxy) for elastic cloud, microservice, and Kubernetes workloads where API-driven automation and horizontal auto-scaling matter. Use dedicated hardware appliances (F5 BIG-IP, Citrix NetScaler ASICs) mainly in on-premise data centers with deterministic line-rate TLS/DDoS silicon or strict regulatory mandates.",
    flow: "On-Prem DC: [ Active/Standby F5 Hardware Pair (CapEx, fixed ceiling) ]  vs  Cloud: [ AWS ALB / Envoy Fleet (OpEx, elastic scale) ]",
    howItWorks: [
      "Hardware LB (F5 BIG-IP, A10): Purpose-built ASICs/FPGAs for SSL offload and L4 switching in physical racks. Pros: predictable sub-millisecond hardware jitter, FIPS 140-3 HSM modules inside the box. Cons: high CapEx ($50k–$250k+), manual procurement lead times, hard capacity ceiling, active-passive idle standby hardware.",
      "Software/Cloud LB (AWS ALB/NLB, Envoy, HAProxy): Runs on commodity x86/ARM servers or cloud hyperplane (AWS Maglev-style SDN). Pros: scales horizontally in minutes via Terraform/IaC, deep Kubernetes/ECS service discovery, pay-as-you-go.",
      "Two-tier modern pattern: Cloud L4 edge (AWS NLB / Global Accelerator) feeding elastic L7 software proxies (ALB or Envoy ingress controllers) close to services."
    ],
    stackExample: {
      title: "HAProxy / Envoy Software LB advantage — GitOps declarative config",
      code: `# Software LBs integrate directly into CI/CD & Service Discovery (zero ticket wait)
# Example: AWS ECS Service automatically registers dynamic container ports into ALB Target Group
resource "aws_ecs_service" "node_api" {
  name            = "node-api"
  desired_count   = 6
  load_balancer {
    target_group_arn = aws_lb_target_group.node_api.arn
    container_name   = "node-app"
    container_port   = 3000
  }
}`
    },
    pitfalls: "A common interview misconception is saying 'hardware LBs handle higher total traffic than software LBs.' A single hardware chassis hits a hard NIC ceiling (e.g., 100–400 Gbps), whereas a distributed software LB plane like AWS NLB (Hyperplane) scales horizontally across hundreds of nodes to terabits per second.",
    rubric: ["Elasticity & IaC automation (software) vs specialized ASIC/HSM on-prem (hardware)", "CapEx + fixed ceiling vs OpEx + horizontal scale-out", "Mention cloud SDN planes (AWS Hyperplane / Maglev)"]
  },
  {
    id: 10,
    chapter: 1,
    q: "What is the difference between a load balancer and an API Gateway?",
    concept: "Traffic management",
    layer: "Edge & DNS",
    stacks: ["AWS", "Node.js", "Python", "React"],
    simPreset: "round-robin",
    tldr: "A Load Balancer focuses on network/HTTP traffic distribution, TLS termination, and health-based failover across server replicas. An API Gateway sits at the business/API management boundary to handle authentication (JWT/OAuth/API keys), per-client rate limiting & quotas, request/response schema validation, versioning, and billing monetization.",
    flow: "React / Partner App ──▶ [ API Gateway: Auth, Quota, Throttling ] ──▶ [ Internal ALB: Health & Replica Balancing ] ──▶ Node / Python",
    howItWorks: [
      "Load Balancer (AWS ALB / NLB): Infrastructure reliability layer. Answers: 'Which healthy server replica gets this packet/request right now?' Priced cheaply per hour + LCU (~$0.008/LCU).",
      "API Gateway (Amazon API Gateway / Kong / Apigee): Product & security contract layer. Answers: 'Who is this caller, is their JWT valid, have they exceeded 100 req/sec on their Free plan, and which microservice owns v2?'",
      "Cost & latency awareness: Amazon API Gateway costs ~$1.00–$3.50 per million requests and adds ~5–15ms. AWS ALB costs a fraction of that at high RPS and natively supports OIDC/Cognito auth + path routing.",
      "Pragmatic split: Use API Gateway for external B2B partner APIs needing API keys, usage plans, and per-tenant throttling; use ALB directly (with WAF) for high-volume first-party React SPA traffic."
    ],
    stackExample: {
      title: "Architecture rule: External B2B via API Gateway vs First-Party SPA via ALB",
      code: `// Pattern A: High-RPS First-Party React App (Cost & Latency Optimal)
// React ──▶ CloudFront + WAF ──▶ ALB ──▶ Node.js (verifies JWT locally with cached JWKS)

// Pattern B: External Partner / SaaS API (Governance & Monetization)
// Partner CLI ──▶ Amazon API Gateway (API Key + Usage Plan: 500 RPS burst, JWT Authorizer)
//             ──▶ VPC Link ──▶ Internal ALB ──▶ Python FastAPI / Node.js Services`
    },
    pitfalls: "Don't blindly stack CloudFront → External ALB → API Gateway → Internal ALB → Ingress Proxy → Service without justifying each hop: every extra proxy adds latency, TLS overhead, timeout mismatch risk, and cloud bill.",
    rubric: ["LB = replica distribution & health vs API GW = auth, quotas, developer contracts", "Mention cost & latency trade-off at high RPS (ALB vs API Gateway pricing)", "Explain when you need both vs ALB alone"]
  },
  {
    id: 11,
    chapter: 2,
    q: "What happens if the primary load balancer fails?",
    concept: "High availability",
    layer: "ALB / NLB",
    stacks: ["AWS", "NGINX"],
    simPreset: "round-robin",
    tldr: "In an Active-Passive pair (on-prem HAProxy/NGINX), VRRP/Keepalived detects missed heartbeats within 1–3 seconds and shifts the floating Virtual IP (VIP) to the standby load balancer. In cloud (AWS ALB/NLB), there is no single primary—AWS runs an Active-Active fleet across multiple AZs and DNS/Hyperplane withdraws a failed LB node automatically.",
    flow: "Active-Passive: LB-1 dies ──(VRRP 2s)──▶ VIP 192.0.2.10 floats to LB-2  |  AWS ALB: Active-Active nodes in AZ-a, AZ-b, AZ-c",
    howItWorks: [
      "Eliminating the SPOF: A load balancer that removes backend SPOFs becomes a SPOF itself unless deployed redundantly.",
      "On-prem VRRP (Keepalived): Primary and Backup share a Virtual IP. Backup listens for VRRP multicast heartbeats every 1s; after 3 missed beats, Backup broadcasts a gratuitous ARP claiming the VIP.",
      "Connection state caveat: Existing TCP streams through LB-1 drop on failover (clients reconnect) unless kernel state-table replication (`conntrackd`) is enabled.",
      "Cloud Active-Active (AWS ALB): An ALB provisions at least one node per enabled AZ (minimum 2 AZs), all active simultaneously behind Route 53 health-checked DNS A-records."
    ],
    stackExample: {
      title: "Keepalived VRRP config (On-Prem) vs Multi-AZ AWS ALB (Cloud)",
      code: `# On-Prem Keepalived (/etc/keepalived/keepalived.conf on LB-Backup)
vrrp_instance VI_1 {
    state BACKUP
    interface eth0
    virtual_router_id 51
    priority 100                 # Primary has priority 150
    advert_int 1                 # 1-second heartbeat
    virtual_ipaddress {
        203.0.113.10/24          # Floating VIP shifts here if Primary dies
    }
}`
    },
    pitfalls: "Make sure the Passive/Standby load balancer runs identical hardware capacity and pre-warmed config—if Active + Passive were running Active-Active at 70% CPU each and one dies, the survivor hits 140% CPU and collapses!",
    rubric: ["Active-Passive floating VIP (VRRP/Keepalived) vs Cloud Active-Active Multi-AZ", "What happens to open TCP connections during failover", "Headroom sizing (N+1 capacity so survivor doesn't overload)"]
  },
  {
    id: 12,
    chapter: 2,
    q: "What happens if both primary and backup load balancers fail?",
    concept: "Disaster recovery",
    layer: "Edge & DNS",
    stacks: ["AWS", "React", "MySQL"],
    simPreset: "all-down",
    tldr: "That entire ingress tier (site/region) becomes unreachable. Recovery requires global DNS/Anycast failover (Route 53 Health Checks or Global Accelerator) to shift traffic to an independent secondary region/cluster, while CloudFront serves cached static React assets and a graceful degraded status page.",
    flow: "Region-A ALB Fleet Down ──▶ Route 53 Edge Health Check Fails (30s) ──▶ DNS Failover to Region-B Warm Standby ALB + Promoted MySQL",
    howItWorks: [
      "Blast-radius isolation: Often both primary and backup LBs die together not from dual hardware failure, but from a bad config push, expired TLS cert, BGP route leak, or regional AWS outage.",
      "Automated DNS / Anycast Failover: Route 53 external health checkers probe Region-A from 15+ global locations every 10s (fast interval). After 3 failures (~30s), DNS switches to Region-B (`us-west-2`).",
      "AWS Global Accelerator option: Uses static Anycast IPs rather than DNS TTLs, shifting traffic across regions in <30 seconds without waiting for stubborn ISP DNS caches.",
      "Data tier promotion: Region-B's cross-region RDS MySQL Read Replica (or Aurora Global Database with <1s RPO) is promoted to Writer before accepting write traffic."
    ],
    stackExample: {
      title: "Route 53 Failover Record + CloudFront Origin Group Automatic Failover",
      code: `// CloudFront Origin Group automatically retries GETs against Secondary Region on 502/503/504
{
  "OriginGroups": {
    "Items": [{
      "Id": "multi-region-api-group",
      "FailoverCriteria": { "StatusCodes": { "Items": [500, 502, 503, 504] } },
      "Members": {
        "Items": [
          { "OriginId": "alb-us-east-1-primary" },
          { "OriginId": "alb-us-west-2-dr" }
        ]
      }
    }]
  }
}`
    },
    pitfalls: "Never automate cross-region database writer promotion purely on a 10-second network blip without fencing the old primary—otherwise both regions accept MySQL writes ('split-brain'), causing irreversible financial/data divergence.",
    rubric: ["Identify common-cause failures (bad config deploy, cert expiry, regional outage)", "Global DNS (Route 53 low TTL) or Anycast (Global Accelerator) failover", "Database promotion & split-brain prevention"]
  },
  {
    id: 13,
    chapter: 2,
    q: "What happens if the load balancer becomes overloaded?",
    concept: "Scalability",
    layer: "ALB / NLB",
    stacks: ["AWS", "Node.js", "React"],
    simPreset: "flash-sale",
    tldr: "When an LB saturates CPU (TLS handshakes), RAM (connection table), or NIC bandwidth, accept queues overflow—causing SYN packet drops, high TLS handshake latency, and HTTP 503 (`SurgeQueue` / spill-over) errors even while backend servers sit idle. Fix by scaling the LB tier horizontally, offloading static/cacheable traffic to CloudFront CDN, and reusing keep-alive connections.",
    flow: "Traffic Flood ──▶ CloudFront Edge Cache (absorbs 85%) ──▶ Multiple Horizontally Scaled ALB Nodes (ECMP / DNS) ──▶ Backends",
    howItWorks: [
      "Symptoms of LB saturation: Client-measured latency spikes (TTFB = 2s) and 503 errors climb, yet Node.js/Python CPU is 20% and backend response time (`TargetResponseTime`) is still 12ms.",
      "AWS ALB internals: ALB scales automatically, but takes several minutes to double capacity. In CloudWatch, `RejectedConnectionCount > 0` or rising `ELB 5XX` proves the LB tier itself is saturated.",
      "Self-managed NGINX/HAProxy internals: Kernel `net.core.somaxconn` backlog fills, ephemeral source ports (`ip_local_port_range`) exhaust at ~64k per backend IP, or RSA TLS handshakes peg CPU.",
      "Mitigations: (1) Put CloudFront + WAF ahead of ALB, (2) use ECDSA certs + TLS 1.3 session resumption, (3) enable backend HTTP keep-alive pooling, (4) request AWS ALB pre-warming before known mega-events."
    ],
    stackExample: {
      title: "Node.js + NGINX tuning to prevent ephemeral port & TLS exhaustion on LB",
      code: `# Linux sysctl + NGINX keepalive pool so LB reuses TCP sockets to Node.js
upstream node_backends {
    server 10.0.1.10:3000;
    server 10.0.2.11:3000;
    keepalive 256; # CRITICAL: reuse warm sockets instead of 64k TIME_WAIT port exhaustion
}
# Also on Node.js: keepAliveTimeout MUST exceed ALB idle timeout (default 60s)!
server.keepAliveTimeout = 65_000;
server.headersTimeout = 66_000;`
    },
    pitfalls: "Subtle production bug: Node.js defaults `keepAliveTimeout` to 5 seconds, while AWS ALB defaults idle timeout to 60 seconds. If Node closes an idle socket at 5s right as ALB sends a request, users see random `502 Bad Gateway` under load! Always set Node `keepAliveTimeout > ALB idle_timeout`.",
    rubric: ["Symptoms: high client latency / RejectedConnectionCount while backend CPU is low", "Identify resource limits (TLS CPU, ephemeral ports, conntrack table)", "Fixes: CDN offload, horizontal LB sharding (DNS/ECMP), HTTP keep-alive tuning"]
  },
  {
    id: 14,
    chapter: 2,
    q: "What happens if the load balancer cannot communicate with backend servers?",
    concept: "Network failure",
    layer: "ALB / NLB",
    stacks: ["AWS", "Node.js"],
    simPreset: "all-down",
    tldr: "Health probes time out (`ConnectTimeout`), targets transition to unhealthy, and incoming requests fail with `502 Bad Gateway` (connection refused/reset) or `504 Gateway Timeout` (dropped packets by Security Group/NACL/route table). If isolated to one AZ, cross-zone routing saves traffic; if all AZs are blocked, ALB enters fail-open or returns 503.",
    flow: "ALB (Subnet-Public) ──✕ Security Group / NACL / Route Table broken ✕──▶ Node.js (Subnet-Private) ──▶ ALB returns 502 / 504",
    howItWorks: [
      "502 vs 504 diagnostic clue: Instant `502 Bad Gateway` means TCP RST (process crashed, wrong port, or listener bound only to `127.0.0.1` instead of `0.0.0.0`). Slow `504 Gateway Timeout` means silent packet drop (AWS Security Group missing ingress rule, NACL deny, or asymmetric route table).",
      "Single-AZ network partition: If only AZ-a's private subnet loses routing, ALB health checks mark AZ-a targets unhealthy and automatically route 100% of traffic to AZ-b and AZ-c targets.",
      "VPC Flow Logs & Reachability Analyzer: In AWS, run VPC Reachability Analyzer between the ALB ENI and Target ENI to pinpoint the exact blocking Security Group or NACL rule in seconds."
    ],
    stackExample: {
      title: "AWS Security Group Least-Privilege Chain + Node 0.0.0.0 Binding",
      code: `// Classic bug: app.listen(3000, "127.0.0.1") rejects ALB packets from VPC subnet!
// Correct: bind to 0.0.0.0 inside container/EC2 and lock down via Security Group
app.listen(3000, "0.0.0.0");

# AWS Security Group rule on Backend SG:
# Allow TCP 3000 ONLY from source = sg-alb-public (never 0.0.0.0/0, never hardcoded ALB IPs!)`
    },
    pitfalls: "Never allowlist AWS ALB IP addresses in backend firewalls—ALB IPs change dynamically as AWS scales the load balancer! Always reference the ALB's Security Group ID (`sg-xxxx`) as the ingress source.",
    rubric: ["Distinguish 502 (TCP RST / localhost bind) vs 504 (firewall/SG drop)", "Single-AZ partition handled by Multi-AZ cross-zone routing", "Reference ALB Security Group ID rather than dynamic ALB IPs"]
  },
  {
    id: 15,
    chapter: 2,
    q: "What happens if all backend servers become unhealthy?",
    concept: "Failover",
    layer: "ALB / NLB",
    stacks: ["AWS", "React", "Python"],
    simPreset: "all-down",
    tldr: "By default, AWS ALB triggers 'Fail-Open' mode: rather than dropping 100% of traffic, it routes requests across ALL registered targets anyway—in case the health check itself was misconfigured! If backends are genuinely dead, you should intercept 502/503s at CloudFront or an ALB fallback rule to serve a static maintenance/read-only response.",
    flow: "0/3 Targets Healthy ──▶ AWS ALB 'Fail-Open' tries all targets ──▶ If still 502/503 ──▶ CloudFront serves S3 graceful fallback JSON/UI",
    howItWorks: [
      "Surprising AWS behavior (Fail-Open): Interviewers love testing this! When 0 targets in an ALB Target Group pass health checks, ALB deliberately fails open and distributes traffic across all registered nodes.",
      "Why Fail-Open exists: Suppose a shared third-party analytics ping inside `/healthz` times out—every server reports 503 on `/healthz`, even though core APIs still work! Fail-open prevents a bogus health check from causing a 100% self-inflicted outage.",
      "When backends truly fail: Configure CloudFront custom error pages / Origin Failover to an S3 static bucket (or ALB fixed-response listener action) returning clean `503 Service Unavailable` with `Retry-After: 30` so React renders a calm read-only mode instead of raw proxy HTML."
    ],
    stackExample: {
      title: "React Graceful Degradation on Structured 503 + Retry-After",
      code: `// React API client — respect Retry-After and fall back to cached local snapshot
const res = await fetch("/api/feed");
if (res.status === 503) {
  const retrySec = Number(res.headers.get("Retry-After") || 30);
  return {
    degraded: true,
    retryInSeconds: retrySec,
    items: JSON.parse(localStorage.getItem("last_good_feed") || "[]")
  };
}`
    },
    pitfalls: "Without a `Retry-After` header and client jittered backoff, millions of open React tabs polling every 1 second during a total outage create a self-DDoS loop that prevents your recovering servers from ever booting cleanly.",
    rubric: ["Explain AWS ALB Fail-Open behavior when 0 targets are healthy", "Graceful static fallback (CloudFront + S3 / custom 503 JSON)", "Return Retry-After header to stop client retry storms"]
  },
  {
    id: 16,
    chapter: 2,
    q: "What happens if health checks incorrectly identify a healthy server as unhealthy?",
    concept: "Health-check configuration",
    layer: "Node & Python Compute",
    stacks: ["Node.js", "Python", "AWS", "MySQL"],
    simPreset: "server-crash",
    tldr: "False-negative health checks trigger 'flapping' and cascading overload: ejecting one server dumps 50% more load onto its peers, making *their* slow health checks time out next until the whole cluster collapses—and if ASG ELB-health-replacement is enabled, AWS needlessly terminates healthy EC2 instances!",
    flow: "Heavy /healthz queries MySQL ──▶ Brief 2.1s spike > 2s timeout ──▶ S1 ejected ──▶ S2/S3 get +50% load ──▶ S2/S3 time out too (Domino collapse!)",
    howItWorks: [
      "Root causes of false negatives: (1) `/healthz` runs an expensive `SELECT 1` on a busy MySQL pool or pings an external payment API, (2) timeout is too aggressive (e.g., 1s timeout during a normal JVM/Python GC pause), (3) `UnhealthyThreshold = 1` (single packet loss evicts server).",
      "Separate Liveness vs Readiness: `/healthz` (Liveness — should ASG kill & replace this VM?) must ONLY check if the local process/event-loop is alive. `/readyz` (Readiness — can it take traffic?) checks critical local warm-up, with cached dependency status.",
      "Hysteresis tuning: Require `UnhealthyThreshold = 3` failures (e.g., 3 × 5s = 15s) to evict, and `HealthyThreshold = 2` passes to re-admit so flapping nodes don't bounce in and out."
    ],
    stackExample: {
      title: "Python FastAPI — Decoupled Liveness (/healthz) vs Cached Readiness (/readyz)",
      code: `# LIVENESS (wire to ASG instance replacement): never touch MySQL or external HTTP!
@app.get("/healthz")
def liveness():
    return {"alive": True}

# READINESS (wire to LB routing, with 5s cached background DB check so probes don't flood MySQL)
@app.get("/readyz")
def readiness(response: Response):
    if not app.state.boot_complete or app.state.shutting_down:
        response.status_code = 503
        return {"ready": False}
    return {"ready": True, "mysql_pool_ok": app.state.cached_db_ok}`
    },
    pitfalls: "Calculate health-check multiplication! If 6 ALB nodes probe `/healthz` every 2 seconds across 50 Node.js servers, and `/healthz` runs a MySQL query, your health checks alone fire **150 SQL queries/sec** 24/7!",
    rubric: ["Explain domino overload & ASG thrashing (terminating good VMs)", "Separate shallow Liveness (/healthz) from Readiness (/readyz)", "Tune timeout + hysteresis (UnhealthyThreshold >= 3)"]
  },
  {
    id: 17,
    chapter: 2,
    q: "What happens if a server crashes while processing a payment request?",
    concept: "Request failure and recovery",
    layer: "State & MySQL",
    stacks: ["React", "Node.js", "Python", "MySQL"],
    simPreset: "server-crash",
    tldr: "The client receives a `502 Bad Gateway` or socket reset without knowing whether the crash happened *before* or *after* the charge committed! Prevent double-charging or lost orders using end-to-end Idempotency Keys persisted in MySQL with ACID transactions and the Transactional Outbox / two-step reservation pattern.",
    flow: "React generates UUID Idempotency-Key ──▶ Server-1 crashes mid-charge (502) ──▶ React retries SAME UUID ──▶ Server-2 checks MySQL & safely resumes/returns",
    howItWorks: [
      "The Two Generals uncertainty: Crash at step A (before Stripe/bank call) → MySQL rolls back uncommitted InnoDB transaction cleanly. Crash at step B (after Stripe succeeded, before MySQL commit/HTTP reply) → dangerous ambiguity!",
      "Step 1 — Persist intent first: Before calling the external payment processor, commit a `payment_intents` row in MySQL (`status = 'PENDING'`, `idempotency_key = UUID` with `UNIQUE` constraint).",
      "Step 2 — Forward Idempotency-Key downstream: Pass the exact same `Idempotency-Key` to Stripe / banking gateway so even if Server 2 re-invokes Stripe on retry, Stripe deduplicates and returns the original charge receipt.",
      "Step 3 — Background reconciliation worker: A Python worker scans stuck `'PENDING'` rows older than 60s and queries the payment gateway by idempotency key to finalize `'SUCCEEDED'` or `'FAILED'`."
    ],
    stackExample: {
      title: "MySQL Idempotency Schema + Python Payment Handler",
      code: `-- MySQL 8.0 InnoDB table ensuring atomic single execution per payment attempt
CREATE TABLE payment_attempts (
  idempotency_key VARCHAR(64) PRIMARY KEY,
  user_id BIGINT NOT NULL,
  amount_cents INT NOT NULL,
  status ENUM('PENDING','SUCCEEDED','FAILED') NOT NULL,
  gateway_ref VARCHAR(128) NULL,
  response_json JSON NULL,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

# Python FastAPI — pass the same idempotency_key through to Stripe/PSP!
charge = stripe.PaymentIntent.create(
    amount=req.amount_cents, currency="usd",
    idempotency_key=idempotency_key  # safe even if Server-1 died right after charging!
)`
    },
    pitfalls: "NEVER configure an HTTP load balancer or NGINX (`proxy_next_upstream`) to automatically retry `POST /payments` on `502/504` unless idempotency keys are strictly enforced end-to-end!",
    rubric: ["Explain before-commit vs after-charge ambiguity", "Record PENDING intent in MySQL with UNIQUE Idempotency-Key BEFORE external call", "Forward same Idempotency-Key to payment gateway + reconciliation cron"]
  },
  {
    id: 18,
    chapter: 2,
    q: "What happens if the load balancer loses its connection to the database indirectly through backend services?",
    concept: "Dependency failure",
    layer: "State & MySQL",
    stacks: ["Node.js", "MySQL", "Redis", "AWS"],
    simPreset: "flash-sale",
    tldr: "If `/healthz` checks the database directly, ALL backend servers simultaneously report unhealthy, causing fleet-wide flapping or fail-open chaos. Instead, keep `/healthz` green, trip a Circuit Breaker around MySQL inside the backend, shed write requests fast (`503` in 2ms instead of hanging threads for 30s), and serve degraded read-only responses from Redis/CloudFront.",
    flow: "MySQL Primary Failover (25s) ──▶ Node Circuit Breaker OPENS ──▶ Reads served from Redis cache | Writes fast-fail 503 (threads stay free!)",
    howItWorks: [
      "Thread/connection starvation hazard: Without a fast timeout and circuit breaker, 10,000 incoming requests all block waiting 30s for MySQL sockets—exhausting Node memory/Python workers so even cached endpoints die.",
      "Do NOT fail LB liveness on shared DB outage: Rebooting or deregistering all 20 Node.js servers won't fix RDS MySQL, and makes recovery much slower once MySQL comes back.",
      "Circuit Breaker + Graceful Degradation: After 5 consecutive MySQL connection errors, open the circuit for 10s: catalog/profile reads still succeed from ElastiCache Redis, while checkout writes immediately return `503` with `Retry-After: 15`."
    ],
    stackExample: {
      title: "Node.js — Fast-Fail Circuit Breaker with Redis Read Fallback during MySQL Failover",
      code: `async function getProduct(productId) {
  // 1. Cache-first: survives 30-60s RDS Multi-AZ MySQL failover seamlessly
  const cached = await redis.get(\`prod:\${productId}\`);
  if (cached) return JSON.parse(cached);

  // 2. If MySQL circuit is OPEN, fail in <1ms instead of hanging connection pool
  if (mysqlBreaker.isOpen()) {
    throw new HttpError(503, "Catalog temporarily in read-cache mode", { retryAfter: 10 });
  }
  const [rows] = await mysqlPool.query({ sql: "SELECT * FROM products WHERE id = ?", timeout: 1500 }, [productId]);
  await redis.setEx(\`prod:\${productId}\`, 300, JSON.stringify(rows[0]));
  return rows[0];
}`
    },
    pitfalls: "When RDS MySQL fails over to its Multi-AZ standby, its DNS CNAME updates to the standby IP. If your Node/Python MySQL driver caches DNS forever or holds stale dead sockets without low TCP connect timeouts, your app stays down even after RDS recovers!",
    rubric: ["Why failing LB health checks on shared DB outage is an anti-pattern", "Circuit breaker to prevent thread/socket exhaustion", "Degraded read-only mode via Redis + DNS TTL awareness on RDS failover"]
  },
  {
    id: 19,
    chapter: 2,
    q: "How would you prevent a single Availability Zone failure from bringing down your application?",
    concept: "Multi-AZ architecture",
    layer: "ALB / NLB",
    stacks: ["AWS", "Node.js", "Python", "MySQL", "Redis"],
    simPreset: "multi-az",
    tldr: "Deploy every tier redundantly across at least 3 Availability Zones (independent power, cooling, and flood plains within a region): Multi-AZ ALB, Auto Scaling Groups balanced across AZ-a/b/c with ≥50% N+1 headroom, Multi-AZ ElastiCache Redis with automatic failover, and RDS MySQL Multi-AZ synchronous standby.",
    flow: "Region us-east-1:  [ AZ-1a (offline ⚡) ]  |  [ AZ-1b: ALB + Node + Redis + RDS Promoted Primary ]  |  [ AZ-1c: ALB + Node + Read Replica ]",
    howItWorks: [
      "Ingress & Compute: Enable ALB across 3 public subnets (1a, 1b, 1c) with cross-zone load balancing. Spread ASG instances evenly across 3 private subnets.",
      "Capacity math (critical!): If 3 AZs run at 85% CPU each and AZ-1a dies, the remaining 2 AZs must carry `3 × 85% / 2 = 127.5%` CPU and will crash! Keep normal steady-state utilization ≤60% across 3 AZs so 2 AZs survive instant failover at 90% while ASG scales out.",
      "NAT Gateway trap: Deploy one NAT Gateway *per AZ*—a single shared NAT Gateway in AZ-1a breaks outbound Stripe/S3 calls for AZ-1b and AZ-1c when AZ-1a fails!",
      "Database tier: RDS MySQL Multi-AZ replicates synchronously at the block level to a standby in another AZ (RPO = 0, automatic DNS failover RTO ≈ 35–60s)."
    ],
    stackExample: {
      title: "Multi-AZ Checklist across Every Layer of the AWS VPC",
      code: `# Every single tier must eliminate cross-AZ single points of failure:
1. Public Subnets (1a, 1b, 1c) : AWS ALB (cross-zone ON) + 3 independent NAT Gateways
2. App Subnets    (1a, 1b, 1c) : Node.js & Python ASGs (min 6 instances = 2 per AZ, target CPU 55%)
3. Cache Subnets  (1a, 1b, 1c) : ElastiCache Redis Multi-AZ with Auto-Failover ON
4. DB Subnets     (1a, 1b, 1c) : RDS MySQL Multi-AZ (Synchronous Standby in 1b + Read Replica in 1c)`
    },
    pitfalls: "Watch out for hidden single-AZ dependencies like a single-AZ NAT Gateway, an EBS volume pinned to AZ-1a without replicas, or zone-pinned Zonal Shift rules without spare capacity.",
    rubric: ["Every tier Multi-AZ (ALB, NAT GW per AZ, Compute ASG, Redis, RDS Multi-AZ)", "Headroom math (3 AZs at <=60% CPU so 2 surviving AZs don't saturate)", "RDS synchronous standby (RPO=0, ~60s RTO)"]
  },
  {
    id: 20,
    chapter: 2,
    q: "How would you recover from a regional infrastructure failure?",
    concept: "Disaster recovery",
    layer: "Edge & DNS",
    stacks: ["AWS", "MySQL", "React"],
    simPreset: "all-down",
    tldr: "Choose a Multi-Region DR tier matched to your business RTO (Recovery Time Objective) and RPO (Recovery Point Objective): Backup & Restore (hours), Pilot Light (10–15m), Warm Standby (1–5m), or Multi-Site Active-Active (<30s), combining Route 53 / Global Accelerator failover, S3 Cross-Region Replication, and Aurora Global Database / RDS cross-region MySQL replicas.",
    flow: "us-east-1 Down ──▶ Route 53 / Global Accelerator ──▶ eu-west-1 / us-west-2 (Aurora Global DB promoted <60s, RPO <1s + ASG scaled up)",
    howItWorks: [
      "Define RTO & RPO first: RTO = max acceptable downtime; RPO = max acceptable data loss (in seconds/minutes of recent writes).",
      "Pilot Light (Cost-effective, RTO ~10m, RPO ~1s): Secondary region runs ONLY live cross-region MySQL replication + core VPC/ALB; Node/Python ASGs sit at minimal/0 and scale out on failover.",
      "Warm Standby (Balanced, RTO ~1–3m, RPO ~1s): Secondary region runs a scaled-down but live full stack (e.g., 20% capacity) continuously taking synthetic canary tests, scaling to 100% on Route 53 cutover.",
      "Active-Active (Mission-critical, RTO <30s): Both regions serve live users via Route 53 Latency Routing, partitioning writes by user home-region or using Aurora Global Write Forwarding."
    ],
    stackExample: {
      title: "AWS DR Strategy Matrix (Memorize these numbers for interviews!)",
      code: `Strategy          | Monthly Cost | RPO (Data Loss) | RTO (Recovery) | AWS Building Blocks
------------------|--------------|-----------------|----------------|-----------------------------------------
Backup & Restore  | $            | 1–24 hours      | 2–8 hours      | AWS Backup cross-region snapshots + IaC
Pilot Light       | $$           | < 1–5 sec       | 10–15 min      | Cross-region RDS Replica live, ASG=0->N
Warm Standby      | $$$          | < 1 sec         | 1–3 min        | Aurora Global DB + 20% live ASG + ALB
Active-Active     | $$$$         | ~0 (sharded)    | < 30 sec       | Route 53 Latency + Multi-Region Shards`
    },
    pitfalls: "An untested DR plan is an illusion! Hardcoded `us-east-1` strings in `.env` files, missing IAM/KMS keys in `us-west-2`, or lower EC2 vCPU quotas in the DR region routinely break failovers unless tested quarterly with GameDays (AWS Fault Injection Service).",
    rubric: ["Frame answer around RTO and RPO trade-offs vs cost", "Compare Pilot Light, Warm Standby, and Active-Active", "Mention EC2 service quotas, KMS keys, and regular DR GameDay drills"]
  },
  {
    id: 21,
    chapter: 3,
    q: "Your application receives 100,000 requests per second. How would you distribute traffic?",
    concept: "Horizontal scaling",
    layer: "Edge & DNS",
    stacks: ["AWS", "React", "Node.js", "Python", "MySQL", "Redis"],
    simPreset: "high-rps",
    tldr: "Layer traffic defence-in-depth so no single tier sees all 100k RPS raw: absorb 70–85% of static/cacheable reads at CloudFront CDN edge, spread the remaining 15–30k dynamic RPS across Multi-AZ ALB nodes into a horizontally autoscaled fleet of stateless Node/Python instances (~500–1,000 RPS/instance → 30–60 containers), serve 95% of data reads from sharded ElastiCache Redis, and batch/queue writes via SQS before MySQL.",
    flow: "100k RPS ──▶ CloudFront Edge (75k cached) ──▶ Multi-AZ ALB (25k dynamic) ──▶ 40 Node/Python Tasks ──▶ Redis Cluster (23k) + RDS MySQL Primary/Replicas (2k)",
    howItWorks: [
      "Back-of-the-envelope math: At 100,000 RPS, if one 4-vCPU Node.js container cleanly handles ~1,000 RPS at P95 < 40ms, handling all 100k dynamically takes ~100 containers (400 vCPUs). Offloading 75% at CloudFront (`s-maxage=30, stale-while-revalidate=60`) drops origin load to 25k RPS (~25–35 containers).",
      "Multi-tier Load Balancing: Route 53 DNS / Anycast → CloudFront PoPs → Multi-AZ AWS ALB (or NLB → Envoy ingress) → Stateless ECS/EKS services.",
      "Protect MySQL at all costs: A single big RDS MySQL writer tops out around 10k–25k simple writes/sec. Use ElastiCache Redis Cluster for hot reads, 3–5 MySQL Read Replicas for cache misses, and SQS queues / write-sharding if write RPS exceeds single-master capacity."
    ],
    stackExample: {
      title: "Node.js + CloudFront Micro-Caching Header (absorbs 80% of 100k RPS spikes)",
      code: `// Even a 5-second shared CDN micro-cache collapses 50,000 RPS on /api/trending to 1 origin req / 5s per PoP!
app.get("/api/trending", async (req, res) => {
  const data = await getTrendingFromRedisOrMySQL();
  res.setHeader("Cache-Control", "public, max-age=2, s-maxage=10, stale-while-revalidate=30");
  res.json(data);
});`
    },
    pitfalls: "Don't forget outbound bandwidth and observability costs at 100k RPS: logging 2 KB JSON per request at 100k RPS generates **17 TB/day** of logs! Sample INFO logs (e.g., 1% head/tail sampling) while keeping 100% of ERROR traces.",
    rubric: ["Do capacity math (CDN offload -> LB -> N stateless instances -> Redis -> MySQL)", "Explain micro-caching (s-maxage) + Redis read offload", "Protect MySQL writer (Read Replicas, SQS async writes, sharding) & log sampling"]
  },
  {
    id: 22,
    chapter: 3,
    q: "Your load balancer becomes a bottleneck while backend servers are underutilized. What would you investigate?",
    concept: "Capacity bottleneck",
    layer: "ALB / NLB",
    stacks: ["AWS", "NGINX", "Node.js"],
    simPreset: "flash-sale",
    tldr: "Investigate five classic LB-side bottlenecks: (1) missing backend HTTP keep-alive causing ephemeral port (`TIME_WAIT`) exhaustion, (2) expensive TLS handshakes without session resumption, (3) deep synchronous WAF/regex payload inspection, (4) single-node LB CPU/NIC saturation (missing DNS/ECMP horizontal sharding), and (5) response buffering of huge downloads through the LB.",
    flow: "Checklist: 1. Backend Keep-Alive & Ephemeral Ports | 2. TLS Handshake CPU | 3. NIC Bandwidth (S3 Presigned URLs!) | 4. Conntrack/FD limits | 5. WAF Regex",
    howItWorks: [
      "1. Ephemeral port starvation: Every LB→Backend IP pair has ~64,000 ports. Without HTTP Keep-Alive, closed sockets sit in `TIME_WAIT` for 60s, capping throughput to ~1,000 RPS per backend IP regardless of idle backend CPU!",
      "2. Large payload hair-pinning: If users upload/download 50 MB videos or CSV exports through the LB, the LB's NIC Gbps saturates while backend CPU is 5%. Offload binary transfers directly to S3 Presigned URLs / CloudFront!",
      "3. TLS CPU & WAF: Check TLS handshake rate (clients creating new connections per call instead of HTTP/2 keep-alive) and complex regex rules in WAF.",
      "4. CloudWatch verification on AWS ALB: Compare `ClientTLSNegotiationErrorCount`, `RejectedConnectionCount`, and `ConsumedLCUs` vs flat `TargetResponseTime`."
    ],
    stackExample: {
      title: "Offloading large payloads off the Load Balancer via S3 Presigned URLs (Python)",
      code: `# Instead of streaming 25 MB uploads/exports through ALB & Python workers:
import boto3
s3 = boto3.client("s3")

@app.post("/api/uploads/presign")
def create_upload_url(filename: str):
    # Browser uploads directly to S3 Edge; ALB handles only a tiny 300-byte JSON call!
    url = s3.generate_presigned_url(
        "put_object",
        Params={"Bucket": "prod-media-uploads", "Key": f"raw/{filename}"},
        ExpiresIn=300
    )
    return {"upload_url": url}`
    },
    pitfalls: "Another sneaky culprit on self-managed NGINX/Envoy: running in single-worker mode (`worker_processes 1` instead of `auto`), pegging Core 0 at 100% while 15 other CPU cores on the LB box sit completely idle!",
    rubric: ["Check backend HTTP keep-alive & ephemeral port exhaustion (TIME_WAIT)", "Check payload bandwidth saturation -> offload to CDN / S3 Presigned URLs", "Check TLS session reuse, multi-core worker config, and WAF inspection overhead"]
  },
  {
    id: 23,
    chapter: 3,
    q: "Traffic suddenly increases 10 times during a flash sale. How would you handle it?",
    concept: "Traffic spikes",
    layer: "Edge & DNS",
    stacks: ["AWS", "React", "Node.js", "Redis", "MySQL"],
    simPreset: "flash-sale",
    tldr: "Reactive CPU autoscaling alone is too slow (2–4 minutes to boot) for an instant 10× flash-sale wall. Combine (1) scheduled pre-warming of ASGs + ALB + Redis caches before launch, (2) CloudFront edge caching of product pages, (3) atomic Redis Lua / DECR inventory reservation instead of MySQL row-lock contention, (4) SQS asynchronous order finalization, and (5) a virtual waiting room / rate limiter for excess demand.",
    flow: "10x Flash Sale ──▶ CloudFront Static/Catalog ──▶ Virtual Waiting Room / WAF Rate Limit ──▶ Node API (Atomic Redis DECR stock) ──▶ SQS Queue ──▶ Python/MySQL Order Worker",
    howItWorks: [
      "Why MySQL dies in flash sales: 50,000 users clicking 'Buy Now' on `SKU-99` (`stock = 500`) contend on the *exact same InnoDB row lock* (`UPDATE inventory SET qty = qty - 1 WHERE sku = 99 AND qty > 0`), freezing all DB threads.",
      "Atomic Redis gatekeeper: Pre-load `stock:SKU-99 = 500` in Redis. Each buy executes an atomic Lua script (`DECR` if `> 0` and user hasn't bought). The 500 winners get pushed to SQS; user #501 is rejected in 0.3ms at Redis without ever touching MySQL!",
      "Pre-scale ahead of the clock: Use Scheduled Scaling on AWS ASG (and request ALB pre-warming for massive jumps) 30 minutes prior to the sale.",
      "Shed non-essential features: Feature-flag off heavy 'Recommended for You' ML widgets during peak checkout minutes."
    ],
    stackExample: {
      title: "Node.js + Redis Lua Script — Atomic Flash-Sale Stock Claim + SQS Queueing",
      code: `// Atomic Redis Lua: guarantees zero overselling at 50k RPS without locking MySQL!
const CLAIM_LUA = \`
  if redis.call('SISMEMBER', KEYS[2], ARGV[1]) == 1 then return -1 end -- already claimed
  local stock = tonumber(redis.call('GET', KEYS[1]) or '0')
  if stock <= 0 then return 0 end
  redis.call('DECR', KEYS[1])
  redis.call('SADD', KEYS[2], ARGV[1])
  return 1
\`;

app.post("/api/flash-sale/claim", async (req, res) => {
  const result = await redis.eval(CLAIM_LUA, { keys: ["stock:sku99", "buyers:sku99"], arguments: [req.user.id] });
  if (result === 0)  return res.status(409).json({ soldOut: true });
  if (result === -1) return res.status(200).json({ status: "already_reserved" });
  await sqs.send(new SendMessageCommand({ QueueUrl: ORDER_Q, MessageBody: JSON.stringify({ userId: req.user.id, sku: "sku99" }) }));
  return res.status(202).json({ status: "reserved", nextPollMs: 1500 });
});`
    },
    pitfalls: "Don't let sold-out status stay uncached: once Redis stock hits 0, push a flag to edge/in-memory cache for 5 seconds so subsequent clicks return 'Sold Out' without even hitting Redis!",
    rubric: ["Pre-warm ASG + ALB ahead of scheduled event (don't rely only on reactive scaling)", "Avoid MySQL hot-row lock contention via atomic Redis Lua inventory gate", "Decouple order persistence via SQS queue + graceful feature shedding / waiting room"]
  },
  {
    id: 24,
    chapter: 3,
    q: "Your application receives millions of concurrent connections. What architectural changes are required?",
    concept: "Connection management",
    layer: "Node & Python Compute",
    stacks: ["AWS", "Node.js", "Python", "Redis"],
    simPreset: "high-rps",
    tldr: "To handle C10M (millions of open sockets like chat, live scores, or notifications), eliminate thread-per-connection blocking servers in favor of non-blocking event-loop gateways (Node.js / Rust / Go / Envoy on `epoll`), horizontally shard a dedicated connection gateway tier behind AWS NLB (L4), strip per-socket RAM footprint below ~10–20 KB, and use Redis Pub/Sub or Kafka to fan out messages across gateway nodes.",
    flow: "5M Clients ──▶ AWS NLB (L4 TCP) ──▶ 100 Stateless Event-Loop WS Gateways (50k conns/node) ──◀ Redis Pub/Sub Bus ◀── Business Services",
    howItWorks: [
      "Math of memory & file descriptors: 5,000,000 connections across 100 gateway VMs = 50,000 sockets/VM. A thread-per-connection server (1 MB stack/thread) would demand 50 GB RAM per VM just for stacks! An event-loop server (`epoll`/`kqueue`, Node `uWebSockets.js` or Go) uses ~15 KB/socket (~750 MB RAM).",
      "OS & Network tuning: Raise `fs.file-max` and `ulimit -n` > 200,000, tune kernel TCP buffer memory (`net.ipv4.tcp_rmem`/`tcp_wmem`), and if behind a proxy, bind multiple private secondary IPs on the backend NIC so the LB isn't capped by the 64k 4-tuple source-port limit.",
      "Decouple Connection State from Compute: Keep long-lived idle sockets on a thin Connection Gateway tier; invoke stateless Python/Node microservices + MySQL ONLY when an actual message/command arrives."
    ],
    stackExample: {
      title: "Linux Kernel + Architecture Split for 50k+ Concurrent Sockets per Gateway Node",
      code: `# /etc/sysctl.d/99-c100k.conf on each Connection Gateway EC2 instance
fs.file-max = 1048576
net.core.somaxconn = 65535
net.ipv4.ip_local_port_range = 1024 65535
net.ipv4.tcp_rmem = 4096 16384 65536   # slim per-socket kernel receive buffer (~16KB default)
net.ipv4.tcp_wmem = 4096 16384 65536

# Architecture rule: NEVER hold a MySQL connection open per connected WebSocket user!
# 5M WS users -> 100 Gateway nodes -> Stateless RPC -> RDS Proxy -> 200 pooled MySQL connections.`
    },
    pitfalls: "Never tie 1 WebSocket connection to 1 database or Redis connection! Use a small shared connection pool + multiplexed Redis Pub/Sub channel subscription per gateway node.",
    rubric: ["Event-driven epoll I/O (not thread-per-connection) + memory/FD math", "Separate thin Stateful Connection Gateway tier from Stateless Business/DB tier", "Overcome 64k ephemeral port limit (L4 NLB client-IP preservation or multi-IP targets)"]
  },
  {
    id: 25,
    chapter: 3,
    q: "Some API endpoints receive significantly more traffic than others. How would you handle this?",
    concept: "Traffic distribution",
    layer: "ALB / NLB",
    stacks: ["AWS", "Node.js", "Python", "MySQL", "Redis"],
    simPreset: "path-routing",
    tldr: "Split hot endpoints out of the monolith into independently scaled Target Groups via ALB Path-Based Routing (e.g., `/api/search/*` → read-optimized elastic pool, `/api/checkout/*` → isolated transactional pool), apply aggressive CDN/Redis caching on hot read endpoints, and separate read models from write databases (CQRS / Read Replicas).",
    flow: "ALB ──▶ /api/feed/* (90% traffic) → Feed Service ASG (30 nodes + Redis + Read Replicas)\n    └──▶ /api/checkout/* (2% traffic) → Checkout ASG (4 isolated nodes + MySQL Primary)",
    howItWorks: [
      "Bulkhead isolation: In a single shared pool, a spike on slow `/api/reports/export` or hot `/api/search` saturates event loops and DB pools, starving revenue-critical `/api/checkout`.",
      "ALB Listener Rules: Route `/api/search*` and `/api/feed*` to their own Target Group + Auto Scaling Group tuned for high RPS (compute-optimized instances + aggressive caching).",
      "Tailored data stores (CQRS): Back `/api/search` with OpenSearch/Redis and MySQL Read Replicas so heavy read volume never competes with checkout transactions on the MySQL Primary.",
      "Per-endpoint rate limits: Apply tighter token-bucket limits on expensive uncached endpoints (e.g., `/api/export`: 5 req/min) than cheap cached endpoints (`/api/feed`: 120 req/min)."
    ],
    stackExample: {
      title: "AWS ALB Path-Based Isolation + Per-Route Express Rate Limit",
      code: `// AWS ALB Listener Priority Rules:
// Priority 10: Path /api/feed*     ──▶ TG-Feed-Read-Heavy (ASG scales 10..80)
// Priority 20: Path /api/reports*  ──▶ TG-Python-Workers  (Isolated bulkhead, max 10)
// Default:     Path /api/*         ──▶ TG-Core-Checkout   (Protected low-latency pool)`
    },
    pitfalls: "Don't split into 40 tiny microservices prematurely—extract only the genuine outliers whose scaling profile, resource footprint (CPU vs I/O vs GPU), or blast-radius criticality sharply diverges from the core app.",
    rubric: ["Isolate hot/heavy routes into dedicated Target Groups (Bulkhead pattern)", "Aggressive edge/Redis caching + Read Replicas (CQRS) for hot reads", "Endpoint-specific rate limits based on query cost"]
  },
  {
    id: 26,
    chapter: 3,
    q: "Your application experiences high latency even though backend CPU utilization is low. What would you investigate?",
    concept: "Network and connection bottlenecks",
    layer: "State & MySQL",
    stacks: ["Node.js", "Python", "MySQL", "AWS"],
    simPreset: "slow-server",
    tldr: "Low CPU + high latency almost always means threads/coroutines are **waiting on I/O or locks**, not computing! Check: (1) MySQL connection pool starvation or row/table lock waits + missing SQL indexes, (2) slow downstream HTTP calls without timeouts, (3) synchronous thread-pool exhaustion (e.g., Python worker count = 4 waiting on network), (4) DNS lookup delays or cross-region network hops, and (5) GC / disk IOPS throttling.",
    flow: "Request (1,800ms total) = [ 2ms Node CPU ] + [ 1,450ms waiting for free MySQL Pool socket / Lock ] + [ 348ms external API wait ]",
    howItWorks: [
      "Distributed Tracing first: OpenTelemetry / AWS X-Ray waterfall trace immediately reveals whether the 1.8s was spent queuing for a DB connection, executing SQL, waiting on Stripe, or stuck before reaching the app.",
      "Connection pool queueing: If Node's `mysql2` pool has `connectionLimit: 10` and a slow unindexed query holds all 10 connections for 500ms, request #11–#100 sit idle in memory waiting for a free socket while Node CPU reads 4%!",
      "Worker starvation in Python/Gunicorn: Running synchronous `requests.get()` inside 4 Gunicorn workers means 4 slow third-party API calls block 100% of server capacity at 1% CPU.",
      "Infrastructure I/O: Check RDS `ReadIOPS`/`WriteIOPS` burst-balance exhaustion (gp2 credits hitting 0) or cross-region DB calls accidentally configured in env vars."
    ],
    stackExample: {
      title: "MySQL Lock & Slow Query Forensics + Node Pool Wait Instrumentation",
      code: `-- 1. Check MySQL active lock waits & unindexed full-table scans immediately:
SELECT pid, state, time, info FROM information_schema.processlist WHERE command != 'Sleep' ORDER BY time DESC;
SELECT * FROM performance_schema.data_lock_waits;

// 2. Instrument Node.js mysql2 pool acquisition latency (catches pool starvation!)
const t0 = performance.now();
const conn = await pool.getConnection();
metrics.histogram("mysql.pool_acquire_ms", performance.now() - t0); // >10ms = pool starved!`
    },
    pitfalls: "Autoscaling on `CPU > 70%` COMPLETELY FAILS during an I/O wait bottleneck! CPU stays at 8% while latency hits 10 seconds and users time out. Always autoscale or alert on **Request Queue Depth / Active Connections / P95 Latency**, not CPU alone.",
    rubric: ["Recognize 'Low CPU + High Latency = I/O wait or lock/pool contention'", "Systematic checklist: Distributed trace -> DB locks/pool -> downstream APIs -> worker threads -> disk IOPS", "Note why CPU-based autoscaling fails to trigger here"]
  },
  {
    id: 27,
    chapter: 3,
    q: "How would you protect your backend from sudden traffic spikes?",
    concept: "Rate limiting and backpressure",
    layer: "Edge & DNS",
    stacks: ["AWS", "Redis", "Python", "Node.js"],
    simPreset: "flash-sale",
    tldr: "Apply layered admission control: block volumetric abuse at the edge with AWS WAF / CloudFront rate-based rules, enforce per-user/per-tenant Token Bucket or Sliding Window rate limits backed by Redis (`429 Too Many Requests`), bound internal concurrency queues with Load Shedding (LIFO/CoDel fast-503 when queue delay exceeds budget), and buffer non-interactive writes in SQS.",
    flow: "Spike ──▶ 1. Edge WAF (IP cap) ──▶ 2. API Token Bucket (429 + Retry-After) ──▶ 3. Concurrency Limiter (Backpressure) ──▶ 4. SQS Buffer",
    howItWorks: [
      "Rate Limiting (fairness): Prevents one abusive script or tenant from consuming > N requests/sec (Token Bucket allows short bursts up to bucket size `B` at refill rate `R`).",
      "Load Shedding & Backpressure (survival): Even legitimate users can collectively exceed your DB's 5,000 RPS limit! Cap max concurrent in-flight requests per Node/Python instance (e.g., max 200 concurrent). Request #201 immediately gets `503` instead of making all 201 requests time out.",
      "Prioritized shedding: Drop anonymous crawlers and background analytics first; preserve authenticated checkout and active payment completions!",
      "Async shock absorber: Accept non-blocking tasks into SQS and process them at a steady worker concurrency matching MySQL's safe write throughput."
    ],
    stackExample: {
      title: "Python FastAPI — Redis Atomic Token Bucket + In-Flight Concurrency Backpressure",
      code: `import asyncio
from fastapi import Request, HTTPException

# Hard per-process backpressure: never let >150 requests pile up & blow memory/DB pool
INFLIGHT_SEMAPHORE = asyncio.Semaphore(150)

@app.middleware("http")
async def backpressure_guard(request: Request, call_next):
    if INFLIGHT_SEMAPHORE.locked():
        return JSONResponse(
            status_code=503,
            headers={"Retry-After": "3"},
            content={"detail": "Server at max concurrency; shedding load cleanly"}
        )
    async with INFLIGHT_SEMAPHORE:
        return await call_next(request)`
    },
    pitfalls: "Unbounded queues are a trap! Putting an unlimited memory queue in front of a maxed-out service only converts fast errors into 30-second timeouts where clients have already hung up anyway—wasting CPU on 'zombie requests'.",
    rubric: ["Distinguish per-client Rate Limiting (429) vs global Load Shedding/Backpressure (503)", "Mention Token Bucket algorithm + Retry-After header", "Prioritized shedding (protect checkout over analytics) + SQS write buffering"]
  },
  {
    id: 28,
    chapter: 3,
    q: "How would you distribute traffic between servers located in different geographical regions?",
    concept: "Global load balancing",
    layer: "Edge & DNS",
    stacks: ["AWS", "React", "MySQL"],
    simPreset: "geo-routing",
    tldr: "Use Global Server Load Balancing (GSLB) via Amazon Route 53 Latency-Based or Geolocation Routing (or AWS Global Accelerator Anycast) paired with CloudFront global edge PoPs. Users in Mumbai, Frankfurt, and Virginia connect to their lowest-latency regional ALB (`ap-south-1`, `eu-central-1`, `us-east-1`), backed by regional read replicas and either home-region sharded writes or Aurora Global Database.",
    flow: "India User ──Route 53 Latency DNS──▶ ap-south-1 ALB (22ms) | US User ──▶ us-east-1 ALB (18ms) | EU User ──▶ eu-central-1 ALB (15ms)",
    howItWorks: [
      "Option 1 — Route 53 Latency-Based Routing: AWS resolves `api.example.com` to whichever AWS region currently gives that user's resolver the lowest network RTT, automatically failing over if a region's Route 53 Health Check turns red.",
      "Option 2 — AWS Global Accelerator (Anycast): Advertises 2 static global IPs from 100+ AWS edge locations; user TCP/TLS terminates/enters the private AWS fiber backbone at the nearest edge PoP and shifts regions in seconds without DNS TTL lag.",
      "The Data Gravity problem: Compute is easy to run in 3 regions, but speed-of-light RTT between Mumbai and Virginia is ~210ms! Avoid synchronous cross-ocean DB calls on every request: read locally from regional Aurora/MySQL Read Replicas + regional Redis, and route writes either via Aurora Global Write Forwarding or shard users by home region."
    ],
    stackExample: {
      title: "Multi-Region Read-Local / Write-Forwarded Pattern (Node.js + Aurora Global MySQL)",
      code: `// Each AWS region injects local Reader endpoint + Global Writer endpoint
const readPool  = mysql.createPool({ host: process.env.LOCAL_REGION_READER_HOST, connectionLimit: 20 });
const writePool = mysql.createPool({ host: process.env.GLOBAL_PRIMARY_WRITER_HOST, connectionLimit: 10 });

// 95% GET traffic stays 100% inside ap-south-1 (<5ms DB RTT); writes route cleanly to writer`
    },
    pitfalls: "Read-after-write consistency across oceans! If an Indian user updates their profile (written to `us-east-1` primary) and immediately refreshes (`ap-south-1` replica has 600ms replication lag), they see old data unless you pin their reads to primary/session-cache for 3 seconds after a mutation.",
    rubric: ["Route 53 Latency/Geolocation DNS vs AWS Global Accelerator Anycast", "Address the cross-region database physics (read-local replicas, home-region sharding)", "Handle read-after-write replication lag consistency"]
  },
  {
    id: 29,
    chapter: 3,
    q: "How would you handle long-running HTTP requests?",
    concept: "Timeouts and connection management",
    layer: "Node & Python Compute",
    stacks: ["React", "Node.js", "Python", "AWS", "MySQL"],
    simPreset: "least-conn",
    tldr: "Convert synchronous long-running HTTP calls (>3–5 seconds, such as PDF generation, video/ML privacy analysis, or bulk MySQL exports) into an **Asynchronous Job Pattern**: immediately enqueue a job to Amazon SQS, write `status='QUEUED'` in MySQL/Redis, and return `HTTP 202 Accepted` with a `job_id` in <30ms. Python workers process it offline while React tracks progress via SSE, WebSockets, or backoff polling.",
    flow: "React POST /exports ──(25ms)──▶ Node writes job + SQS ──▶ Returns 202 {jobId} | Python Worker pulls SQS ──▶ Uploads S3 ──▶ SSE/Poll notifies React",
    howItWorks: [
      "Why holding HTTP open for 90s is fragile: (1) AWS ALB default idle timeout is 60s (API Gateway hard max is 29s!), causing `504 Gateway Timeout` while the backend keeps burning CPU, (2) user mobile network switches drop the socket, (3) rolling deployments wait or kill long connections.",
      "Async `202 Accepted` workflow: Decouples client network lifetime from compute duration, gives automatic retries & dead-letter queues (DLQ) in SQS, and lets you scale heavy Python worker ASGs solely on SQS `ApproximateNumberOfMessagesVisible`!",
      "Streaming exception (LLM tokens / live logs): If streaming output progressively, send SSE (`text/event-stream`) with periodic heartbeat frames every 15s so the ALB idle timer never expires."
    ],
    stackExample: {
      title: "Node.js 202 Accepted Producer + Python SQS Consumer + React Status Polling",
      code: `// 1. Node.js API — returns in 18ms, never hits ALB 60s timeout
app.post("/api/reports", async (req, res) => {
  const jobId = crypto.randomUUID();
  await mysqlPool.execute("INSERT INTO jobs (id, user_id, status) VALUES (?, ?, 'QUEUED')", [jobId, req.user.id]);
  await sqs.send(new SendMessageCommand({ QueueUrl: REPORT_QUEUE, MessageBody: JSON.stringify({ jobId }) }));
  res.status(202).location(\`/api/jobs/\${jobId}\`).json({ jobId, status: "QUEUED" });
});

// 2. React — polls /api/jobs/:id (or listens on SSE) until status === "COMPLETED" -> S3 signed download link`
    },
    pitfalls: "Never simply crank AWS ALB idle timeout up to 1,800 seconds as your primary 'fix'—that turns slow endpoints into easy Slowloris/connection-exhaustion targets and makes zero-downtime deployments take 30 minutes to drain!",
    rubric: ["Why synchronous long HTTP fails (29s API GW / 60s ALB timeout, deploy drain, mobile drops)", "HTTP 202 Accepted + SQS Queue + Worker + Job status endpoint/SSE", "Scale worker fleet on SQS queue depth; mention SSE heartbeats when streaming is truly needed"]
  },
  {
    id: 30,
    chapter: 3,
    q: "How would you prevent traffic overload during autoscaling delays?",
    concept: "Capacity planning",
    layer: "Deployment & Ops",
    stacks: ["AWS", "Node.js", "Python"],
    simPreset: "flash-sale",
    tldr: "Close the 60–180 second autoscaling cold-start gap with four levers: (1) maintain N+1 headroom by scaling out early (e.g., Target Tracking at 50–55% utilization or queue-depth lead indicators, not 85% CPU), (2) use pre-baked AMIs / slim containers + ASG Warm Pools (stopped pre-initialized EC2 instances booting in ~15s), (3) Predictive/Scheduled Scaling for recurring peaks, and (4) SQS buffering + Load Shedding as a safety valve.",
    flow: "Traffic Ramps ──▶ Trigger at 50% CPU (Headroom absorbs 45s boot) ──▶ ASG Warm Pool / Slim Fargate Task boots in 15s ──▶ Excess buffered/shed",
    howItWorks: [
      "Anatomy of autoscaling lag: Metric aggregation (30–60s) + ASG alarm decision (15s) + VM/container launch & runtime pull (30–90s) + ALB `HealthyThreshold` checks (10–15s) = **2 to 3 minutes** before a new node takes its first request!",
      "Cut boot time 5×: Never run `apt-get install`, `npm install`, or `pip install` inside EC2 `UserData` at scale-out time! Bake golden AMIs (Packer) or multi-stage minimal Docker images, and enable **AWS ASG Warm Pools** (pre-initialized stopped instances ready in seconds).",
      "Scale on leading indicators: Trigger scale-out on `RequestCountPerTarget` or `SQS BacklogPerInstance` (reacts instantly to arrival rate) rather than lagging 1-minute average CPU.",
      "Asymmetric policy: Scale OUT aggressively (in 30s steps), scale IN conservatively (5–10 min cooldown) so brief dips don't prematurely terminate warm capacity."
    ],
    stackExample: {
      title: "AWS Auto Scaling Group — Warm Pool + Fast RequestCountPerTarget Policy",
      code: `# AWS CLI: Add a Warm Pool of pre-initialized instances to cut scale-out from 150s -> 20s
aws autoscaling put-warm-pool \\
  --auto-scaling-group-name prod-node-api-asg \\
  --pool-state Stopped \\
  --min-size 4

# Scale on ALB RequestCountPerTarget = 600 (when bench max is 1,000 -> 40% instant buffer!)`
    },
    pitfalls: "Beware cold-cache shock on newly launched servers: if a fresh instance has empty local JIT/in-memory caches and immediately gets equal share of traffic, it times out! Turn on ALB Target Group `slow_start.duration_seconds = 30` to ramp traffic linearly.",
    rubric: ["Break down why autoscaling lags (metric window + VM boot + health checks)", "Cut boot time (pre-baked AMIs/containers, ASG Warm Pools) + scale early at ~50-55% headroom", "Use leading indicators (RequestCountPerTarget/SQS), ALB slow-start, and load shedding safety net"]
  }
];
