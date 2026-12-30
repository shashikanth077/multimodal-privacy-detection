/* ==========================================================================
   System Design Scenario Playbooks — Part 2 (Chapters 4–6, Questions 31–60)
   Reference Stack: AWS · React · Node.js · Python · MySQL (+ Redis & SQS)
   ========================================================================== */

window.SD_QUESTIONS_PART2 = [
  {
    id: 31,
    chapter: 4,
    q: "You have multiple application versions running. How would you gradually route traffic to the new version?",
    concept: "Canary deployment",
    layer: "Deployment & Ops",
    stacks: ["AWS", "Node.js", "Python", "MySQL"],
    simPreset: "canary",
    tldr: "Use a Canary Deployment with ALB Weighted Target Groups (or Argo Rollouts / CodeDeploy): send 2% → 10% → 25% → 50% → 100% of live traffic to `v2` Target Group while an automated gate compares `v2` HTTP 5xx rate and P95 latency against `v1`, snapping back to `0%` instantly if alarms fire.",
    flow: "ALB Listener ──▶ [ TG-v1 (Stable): 95% ] + [ TG-v2 (Canary): 5% ] ──▶ CloudWatch Alarm watches 5xx/P95 ──▶ Auto-promote or Auto-rollback",
    howItWorks: [
      "Blast-radius containment: A bug that only triggers on production payloads hits at most 2–5% of requests for a couple minutes instead of taking down 100% of customers.",
      "Session affinity during canary: Enable target-group-level stickiness during progressive shifts if a user's multi-step React checkout shouldn't flip-flop between `v1` and `v2` responses mid-session.",
      "Database backward compatibility (Expand-and-Contract): Both `v1` and `v2` run against the *same* live MySQL database simultaneously! Schema migrations must be additive first (add nullable column, dual-write), never `DROP`/`RENAME` a column `v1` still queries.",
      "Automated verification: Compare canary metrics against a baseline slice of `v1` running at the exact same time of day."
    ],
    stackExample: {
      title: "Expand-and-Contract MySQL Migration + ALB Canary Shift",
      code: `-- SAFE MySQL schema change while v1 (90%) and v2 (10%) run simultaneously:
-- Step 1 (Deploy before v2): Expand — additive, non-blocking INPLACE DDL
ALTER TABLE users ADD COLUMN phone_e164 VARCHAR(20) NULL, ALGORITHM=INPLACE, LOCK=NONE;
-- Step 2: Shift ALB canary 5% -> 25% -> 100% to v2 (reads/writes phone_e164)
-- Step 3 (Days later, after v1 retired): Contract — drop legacy phone_raw column`
    },
    pitfalls: "Forgetting frontend + backend version skew: if React `v2` bundle calls a new `/api/v2/discounts` endpoint while ALB still sends 90% of requests to backend `v1`, 90% of calls 404! Always deploy backward-compatible backend APIs *before* flipping the React CDN bundle.",
    rubric: ["Progressive traffic shift (1% -> 10% -> 50% -> 100%) with automated 5xx/latency rollback", "Expand-and-Contract backward-compatible MySQL schema rule", "Handle React SPA / API version skew"]
  },
  {
    id: 32,
    chapter: 4,
    q: "You want to deploy a new version without downtime. How would you configure traffic routing?",
    concept: "Blue-green deployment",
    layer: "Deployment & Ops",
    stacks: ["AWS", "Node.js", "Python"],
    simPreset: "canary",
    tldr: "Use Blue-Green Deployment: provision an identical parallel 'Green' environment (`TG-Green`) alongside live 'Blue' (`TG-Blue`), run smoke & synthetic tests directly against Green via a private test listener/header, then atomically flip the ALB production listener rule from `TG-Blue (100%)` to `TG-Green (100%)` while keeping Blue warm for instant 1-second rollback.",
    flow: "1. Live traffic → TG-Blue (100%) | Smoke test → TG-Green (port 8443)\n2. Atomic ALB Rule Flip → TG-Green (100%) | TG-Blue drains in-flight & waits warm 30m for instant rollback",
    howItWorks: [
      "Zero mixed-version window (optional): Unlike long rolling updates where half the fleet runs old code for 20 minutes, Blue-Green swaps traffic atomically at the ALB listener.",
      "Pre-flight validation: Expose `TG-Green` on an internal test host header (`X-Env: green` on ALB rule priority 1) so QA/CI Playwright tests verify the exact production build against real dependencies before any customer sees it.",
      "Graceful cutover: Old in-flight TCP requests on `TG-Blue` finish cleanly via connection draining while all new requests land on `TG-Green`.",
      "Instant rollback guarantee: Keep `TG-Blue` running untouched for 30–60 minutes post-cutover—if error budgets burn, one ALB listener update restores `TG-Blue` in <2 seconds."
    ],
    stackExample: {
      title: "AWS ALB Header-Gated Pre-Test + Atomic Blue-Green Listener Flip",
      code: `# 1. Before cutover: Rule Priority 1 lets CI test Green live while users stay on Blue!
#    IF HTTP Header X-Stage == "green-smoke" ──▶ Forward to TG-Green
#    DEFAULT                                 ──▶ Forward to TG-Blue

# 2. Cutover after smoke tests pass (atomic, zero dropped connections):
aws elbv2 modify-listener --listener-arn $PROD_LISTENER_ARN \\
  --default-actions Type=forward,TargetGroupArn=$TG_GREEN_ARN`
    },
    pitfalls: "Watch your MySQL `max_connections` math during Blue-Green! Because both Blue (say 30 Node containers × 10 pool = 300 conns) AND Green (300 conns) run concurrently during the soak window, your database temporarily sees **2× connection count** (use RDS Proxy!).",
    rubric: ["Provision parallel Green stack & run smoke tests via test header/port", "Atomic ALB listener flip + connection draining on Blue", "Keep Blue warm for instant rollback + account for 2x temporary DB connections"]
  },
  {
    id: 33,
    chapter: 4,
    q: "You want to send 10% of traffic to a new application version and 90% to the existing version. How?",
    concept: "Weighted routing",
    layer: "ALB / NLB",
    stacks: ["AWS", "NGINX", "React"],
    simPreset: "canary",
    tldr: "Configure ALB Listener Weighted Forward Actions across two Target Groups (`TG-v1` weight `90`, `TG-v2` weight `10`), or Route 53 Weighted DNS records across two stacks. At Layer 7 ALB, traffic splits accurately per request (90/10) without being distorted by ISP DNS caching.",
    flow: "ALB HTTPS:443 Forward Action ──▶ [ TargetGroup-v1 (weight: 90) ] + [ TargetGroup-v2 (weight: 10) ]",
    howItWorks: [
      "ALB Weighted Target Groups (preferred inside a region): Takes effect immediately (0 seconds DNS propagation delay), splits per HTTP request, and automatically stops sending the 10% to `TG-v2` if `TG-v2` becomes unhealthy.",
      "Optional Target Group Stickiness: Turn on `stickiness.enabled = true` (e.g., 1 hour) on the weighted rule if a user picked into the 10% `v2` bucket should consistently experience `v2` on every page refresh.",
      "Route 53 Weighted DNS (when comparing two completely separate infrastructures/ALBs): Uses DNS weights (90 vs 10) with `TTL = 60s`, useful for Blue/Green VPC or cluster migrations, though slightly coarser due to resolver caching."
    ],
    stackExample: {
      title: "AWS CLI — Exact 90% / 10% Weighted Target Group Rule on ALB",
      code: `aws elbv2 modify-rule \\
  --rule-arn arn:aws:elasticloadbalancing:us-east-1:123456789012:listener-rule/app/prod-alb/111/222/333 \\
  --actions '[{
    "Type": "forward",
    "ForwardConfig": {
      "TargetGroups": [
        { "TargetGroupArn": "arn:aws:...:targetgroup/node-v1/aaa", "Weight": 90 },
        { "TargetGroupArn": "arn:aws:...:targetgroup/node-v2/bbb", "Weight": 10 }
      ],
      "TargetGroupStickinessConfig": { "Enabled": true, "DurationSeconds": 3600 }
    }
  }]'`
    },
    pitfalls: "Size `TG-v2` properly before scaling beyond 10%! If `TG-v1` has 20 instances and `TG-v2` only has 1 canary instance, a 10% weight already puts **2× per-instance load** on that lone `v2` box (10% of 20 = 2 instances worth of traffic), skewing latency comparisons!",
    rubric: ["ALB Weighted Target Groups (90 / 10) vs Route 53 Weighted DNS", "Explain why ALB L7 beats DNS for instant cutover & exact percentages", "Mention per-instance capacity parity (don't overload a tiny canary pool) & stickiness"]
  },
  {
    id: 34,
    chapter: 4,
    q: "How would you route requests based on URL paths?",
    concept: "Path-based routing",
    layer: "ALB / NLB",
    stacks: ["AWS", "React", "Node.js", "Python"],
    simPreset: "path-routing",
    tldr: "Use a Layer 7 Load Balancer (AWS ALB or NGINX/Envoy) with prioritized Path Pattern Listener Rules under one unified domain (`example.com`): e.g., `/api/ml/*` forwards to the Python FastAPI Target Group, `/api/*` forwards to the Node.js Target Group, and `/*` serves the React SPA—eliminating browser CORS preflight overhead!",
    flow: "https://app.example.com\n ├── /api/ml/*      ──▶ Python FastAPI Target Group (port 8000)\n ├── /api/orders/*  ──▶ Node.js Express Target Group (port 3000)\n └── /*             ──▶ CloudFront / React Static Build",
    howItWorks: [
      "Ordered rule evaluation: ALB evaluates listener rules strictly from lowest priority number (1, 10, 20...) to `default`. Always place specific prefixes (`/api/ml/*` at priority 10) BEFORE broader prefixes (`/api/*` at priority 20)!",
      "Zero-CORS speedup: Because React (`/*`), Node (`/api/*`), and Python (`/api/ml/*`) share the exact same scheme + origin (`https://app.example.com`), browsers send zero extra `OPTIONS` CORS preflight round-trips and share `SameSite=Strict` cookies cleanly.",
      "Strangler Fig migration: Path routing is the #1 pattern for incrementally carving endpoints out of a legacy monolith into new Node/Python microservices without changing client URLs."
    ],
    stackExample: {
      title: "NGINX / ALB Path-Based Microservice Routing across React, Node.js & Python",
      code: `# Rule Evaluation Order (Most Specific -> Least Specific):
# Priority 10 : Path == /api/ml/*       ──▶ TG-Python-FastAPI (GPU/CPU ML inference)
# Priority 20 : Path == /api/payments/* ──▶ TG-Python-Payments (PCI isolated pool)
# Priority 30 : Path == /api/*          ──▶ TG-Node-Core-API   (Catalog, auth, users)
# Default     : Path == /*              ──▶ Static React SPA   (or CloudFront S3 origin)`
    },
    pitfalls: "AWS ALB forwards the **full original path** (`/api/ml/predict`) untouched to your backend—it does NOT automatically strip `/api/ml` unless you configure URL rewrite middleware or mount FastAPI with `root_path` / router prefix `/api/ml`!",
    rubric: ["L7 HTTP inspection required (ALB/NGINX, not L4 NLB)", "Rule priority ordering (specific paths before wildcard /api/*)", "Same-origin advantage (eliminates CORS preflights) + path-prefix preservation note"]
  },
  {
    id: 35,
    chapter: 4,
    q: "How would you route requests based on domain names?",
    concept: "Host-based routing",
    layer: "ALB / NLB",
    stacks: ["AWS", "React", "Node.js", "Python"],
    simPreset: "path-routing",
    tldr: "Configure Layer 7 Host-Header Routing on a single shared ALB paired with SNI (Server Name Indication) multi-domain TLS certificates: point `app.example.com`, `api.example.com`, and `admin.example.com` via Route 53 Alias records to the same ALB, and match the HTTP `Host` header in listener rules to dispatch each subdomain to its own Target Group.",
    flow: "Single Shared ALB (SNI ACM Certs)\n ├── Host: app.example.com    ──▶ TG-React-SSR\n ├── Host: api.example.com    ──▶ TG-Node-API\n └── Host: ml.example.com     ──▶ TG-Python-Inference",
    howItWorks: [
      "TLS SNI (Server Name Indication): During the TLS `ClientHello`, the browser sends the target hostname in cleartext SNI so the single ALB HTTPS:443 listener automatically selects the matching ACM certificate (or a wildcard `*.example.com` cert).",
      "Cost consolidation: Running one shared ALB across 10 internal/microservice subdomains saves 9× fixed base ALB hourly charges (~$16–$22/month per ALB before LCUs) while keeping backends isolated in separate Target Groups.",
      "Combinable conditions: Combine Host + Path + Source IP in a single ALB rule—for instance, `Host == admin.example.com` AND `SourceIP in CorporateVPN_CIDR` → `TG-Admin`, else fixed `403 Forbidden`."
    ],
    stackExample: {
      title: "AWS ALB Host-Header Rule with Corporate CIDR Guard for Admin Portal",
      code: `# ALB Listener Rule (Priority 5) — Lock admin subdomain at the Load Balancer edge
Conditions:
  - Field: host-header
    Values: ["admin.example.com"]
  - Field: source-ip
    Values: ["198.51.100.0/24"]   # Corporate WireGuard / VPN CIDR
Actions:
  - Type: authenticate-oidc       # Enforce SSO right at ALB before hitting backend!
  - Type: forward
    TargetGroupArn: arn:aws:...:targetgroup/admin-node-tg`
    },
    pitfalls: "Beware of `Host` header injection vulnerabilities if your backend constructs password-reset links using raw `req.headers.host`! Validate allowed `Host` headers both in ALB listener rules (default action = 404/421 for unknown hosts) and in Node/Python config.",
    rubric: ["Inspect HTTP Host header at L7 + TLS SNI for multi-domain certificates", "Consolidate multiple subdomains onto one ALB to save cost while isolating Target Groups", "Default catch-all rule returning 404 for unrecognized Host headers (security)"]
  },
  {
    id: 36,
    chapter: 4,
    q: "How would you route traffic based on geographic location?",
    concept: "Geo-routing",
    layer: "Edge & DNS",
    stacks: ["AWS", "MySQL", "React"],
    simPreset: "geo-routing",
    tldr: "Use Amazon Route 53 **Geolocation Routing** when you need deterministic country/continent rules (e.g., GDPR EU data residency pinning Germany/France users strictly to `eu-central-1`, India RBI payment rules to `ap-south-1`), or **Latency-Based / Geoproximity Routing** when your goal is lowest network latency with automatic cross-region failover.",
    flow: "Route 53 EDNS0 Geo Lookup:\n ├── Country: DE / FR (GDPR) ──▶ eu-central-1 ALB + EU MySQL Shard\n ├── Country: IN             ──▶ ap-south-1 ALB  + IN MySQL Shard\n └── Default (*)             ──▶ us-east-1 ALB   + Global Fallback",
    howItWorks: [
      "Geolocation vs Latency-Based distinction (classic interview trap!): Geolocation routes strictly by political boundary (User in India → `ap-south-1` even if `ap-southeast-1` Singapore has lower ping today). Latency-Based routes by measured AWS network RTT.",
      "EDNS0 Client Subnet (`ecs`): Route 53 inspects the client's truncated IP prefix passed by public DNS resolvers (`8.8.8.8`, `1.1.1.1`) so it geolocates the *actual user*, not the DNS resolver's data center.",
      "Always define a `Default (*)` record: Some IPs (satellite, private VPNs, unmapped ranges) don't match any country code—without a `Default` Route 53 record, those users get `NXDOMAIN`!",
      "App-layer geo awareness: CloudFront also injects `CloudFront-Viewer-Country: IN` HTTP headers so React/Node can localize currency (`₹`), tax rules, and language on the first render."
    ],
    stackExample: {
      title: "Node.js reading CloudFront Geo Headers + Data-Residency Guard",
      code: `app.use((req, res, next) => {
  const country = req.headers["cloudfront-viewer-country"] || "US";
  req.geo = {
    country,
    currency: country === "IN" ? "INR" : ["DE", "FR", "NL"].includes(country) ? "EUR" : "USD",
    gdprRegion: ["DE", "FR", "NL", "IE", "SE", "ES", "IT"].includes(country)
  };
  next();
});`
    },
    pitfalls: "If your Geo-routing exists for **legal data sovereignty** (e.g., regulated banking/health records must never leave EU/India), do NOT configure automatic Route 53 DNS failover from `eu-central-1` into `us-east-1`! Fail over to a second EU region (`eu-west-1` Dublin) instead.",
    rubric: ["Contrast Geolocation (compliance/localization) vs Latency-Based (pure speed)", "Always configure a Default (*) catch-all geo record + EDNS0 Client Subnet", "Keep failover inside compliant jurisdiction boundaries (e.g., Frankfurt -> Dublin for GDPR)"]
  },
  {
    id: 37,
    chapter: 4,
    q: "Your application uses WebSockets. How does load balancing work with persistent connections?",
    concept: "WebSocket load balancing",
    layer: "Node & Python Compute",
    stacks: ["React", "Node.js", "Redis", "AWS"],
    simPreset: "least-conn",
    tldr: "WebSockets start as an HTTP/1.1 `Upgrade: websocket` handshake (`101 Switching Protocols`) and then stay pinned as a long-lived full-duplex TCP tunnel to ONE backend server. Balance initial connections using **Least Connections** (never sticky cookies needed once upgraded), send periodic ping/pong heartbeats before ALB idle timeout, and synchronize cross-server broadcasts via **Redis Pub/Sub**.",
    flow: "User-A (WS pinned → Node-1) ──chat msg──▶ Node-1 publishes to Redis Pub/Sub ──▶ Node-2 pushes down WS to User-B!",
    howItWorks: [
      "AWS ALB natively supports `ws://` and `wss://`: ALB inspects the `Connection: Upgrade` header, routes the handshake via L7 rules (e.g., `/ws/*`), and holds the upgraded bidirectional stream open.",
      "Cross-server messaging problem: User A's socket lives on `Node-1` while User B's socket lives on `Node-2`. `Node-1` cannot write directly to `Node-2`'s socket memory—so every Node instance subscribes to ElastiCache Redis Pub/Sub (e.g., `socket.io-redis-adapter`).",
      "Deployments & reconnection storm: When `Node-1` deploys or scales in, its 20,000 connected React clients disconnect at once! Build randomized jitter (`500ms–8,000ms`) into React's reconnect logic and pass `last_event_id` to fetch missed messages."
    ],
    stackExample: {
      title: "Node.js WebSocket Heartbeat + React Jittered Reconnect with Resume Offset",
      code: `// Node.js ('ws' + Redis Pub/Sub) — 25s ping keeps socket alive under ALB 60s idle timeout
setInterval(() => {
  wss.clients.forEach((ws) => { if (ws.isAlive === false) return ws.terminate(); ws.isAlive = false; ws.ping(); });
}, 25_000);

// React client — jittered exponential reconnect prevents thundering herd on rolling deploy!
function scheduleReconnect(attempt, lastSeqId) {
  const base = Math.min(10_000, 500 * 2 ** attempt);
  const jitter = Math.random() * base;
  setTimeout(() => connectWebSocket(\`wss://api.example.com/ws?since=\${lastSeqId}\`), jitter);
}`
    },
    pitfalls: "After a traffic spike subsides or new servers scale out, old servers retain sticky long-lived WebSockets while newly booted servers sit nearly empty! Periodically recycle max connection age (e.g., graceful close frame `1001 Going Away` after 2–4 hours with jitter) so Least Connections naturally rebalances the fleet.",
    rubric: ["HTTP 101 Upgrade handshake -> persistent pinned TCP stream (use Least Connections)", "Redis Pub/Sub backplane so users on different servers exchange real-time events", "Heartbeat pings (< ALB idle timeout), jittered client reconnect, and max-connection-age rebalancing"]
  },
  {
    id: 38,
    chapter: 4,
    q: "How would you handle SSL/TLS termination at the load balancer?",
    concept: "SSL termination",
    layer: "ALB / NLB",
    stacks: ["AWS", "Node.js", "Python"],
    simPreset: "round-robin",
    tldr: "Terminate public HTTPS (TLS 1.3) on the AWS ALB using AWS Certificate Manager (ACM) auto-renewed certificates—offloading asymmetric crypto and centralizing cert lifecycle—while forwarding internal traffic over your isolated private VPC subnet (or re-encrypting via mTLS/HTTPS to backends for PCI/HIPAA zero-trust compliance).",
    flow: "Browser ──[TLS 1.3 Public ACM Cert]──▶ AWS ALB (Terminates & inspects WAF/L7) ──[Private VPC HTTP or Internal TLS]──▶ Node / Python",
    howItWorks: [
      "Centralized certificate operations: ACM automatically renews certs 60 days before expiry with zero restarts across hundreds of EC2/ECS containers; private keys never touch application disk.",
      "Preserve original scheme headers: Because backend Node/Python receives HTTP on port 3000, ALB injects `X-Forwarded-Proto: https` and `X-Forwarded-For: <client-ip>`. Configure Express (`app.set('trust proxy', true)`) and FastAPI (`--proxy-headers`) so `Secure` cookies and redirect URLs don't downgrade to `http://`!",
      "Enforce HTTPS everywhere: Add an ALB HTTP:80 listener rule returning an immediate `301 Permanent Redirect` to `https://#{host}:443/#{path}?#{query}` plus `Strict-Transport-Security` (HSTS) headers.",
      "End-to-End TLS (SSL Bridging / Re-encryption): In banking/healthcare, ALB terminates public TLS (so WAF & path rules still work!) and opens a *second* backend TLS session to Node/Python."
    ],
    stackExample: {
      title: "Node.js Express Trust-Proxy + HSTS Security Headers behind TLS-Terminating ALB",
      code: `// Crucial when TLS terminates at AWS ALB:
app.set("trust proxy", 1); // trust 1st hop (ALB) for req.ip & req.secure (X-Forwarded-Proto)

app.use((req, res, next) => {
  res.setHeader("Strict-Transport-Security", "max-age=63072000; includeSubDomains; preload");
  next();
});`
    },
    pitfalls: "Never set `trust proxy` to `true` if your backend port 3000 is reachable directly from the public internet—an attacker could spoof `X-Forwarded-For: 127.0.0.1` to bypass IP rate limits! Lock port 3000 strictly to the ALB Security Group.",
    rubric: ["ACM centralized auto-renewal + TLS 1.3 offload at ALB", "HTTP:80 -> HTTPS:443 301 redirect + HSTS + X-Forwarded-Proto ('trust proxy')", "When to use VPC HTTP offload vs Backend TLS Re-encryption vs L4 TLS Passthrough"]
  },
  {
    id: 39,
    chapter: 4,
    q: "How would you ensure that one customer's traffic does not affect another customer's traffic?",
    concept: "Tenant isolation",
    layer: "Node & Python Compute",
    stacks: ["AWS", "Redis", "Python", "MySQL"],
    simPreset: "path-routing",
    tldr: "Prevent the multi-tenant 'Noisy Neighbor' problem using **Per-Tenant Rate Limits & Concurrency Quotas** (Redis token buckets keyed by `tenant_id`), **Bulkhead Worker Pools / Shuffle Sharding** (isolating each tenant to a tiny subset of nodes), **Fair-Queueing SQS FIFO (`MessageGroupId = tenant_id`)**, and enterprise **Silo Target Groups** for VIP customers.",
    flow: "Tenant-A Flood (50k reqs) ──▶ Per-Tenant Quota (429) + Shuffle Shard (Nodes 2 & 5 only) ──▶ Tenant-B on Nodes 1,3,4,6 sees 0ms impact!",
    howItWorks: [
      "1. Admission fairness: Key rate limiters by authenticated `tenant_id` (from JWT / API key), never just global RPS—so Tenant A's runaway cron gets `429` while Tenant B's requests pass untouched.",
      "2. Shuffle Sharding (AWS favorite pattern!): Out of an 8-node fleet, assign each tenant a unique virtual shard of 2 nodes (`8 choose 2 = 28` combinations). Even if Tenant A crashes both of its nodes, 27/28 other tenants keep at least 1 completely unaffected node!",
      "3. Async queue fairness: In standard FIFO/worker queues, Tenant A dumping 1,000,000 jobs blocks Tenant B's 1 job for hours. Use SQS FIFO with `MessageGroupId = tenant_id` or weighted fair queueing across per-tier queues (`high-priority-enterprise`, `standard`).",
      "4. Database isolation: Enforce query execution timeouts (`MAX_EXECUTION_TIME` in MySQL) and separate DB schemas/shards for enterprise tenants."
    ],
    stackExample: {
      title: "MySQL Per-Query Timeout + Python Deterministic 2-Node Shuffle Sharding Helper",
      code: `# Deterministic Shuffle Sharding: maps tenant_id to k=2 out of N=8 backend pools
import hashlib

def tenant_shard_nodes(tenant_id: str, nodes: list[str], k: int = 2) -> list[str]:
    ranked = sorted(nodes, key=lambda n: hashlib.sha256(f"{tenant_id}:{n}".encode()).hexdigest())
    return ranked[:k]  # Overlap with another random tenant is only (2/8)*(1/7) = 3.5%!

-- MySQL 8.0: kill runaway noisy-neighbor reporting queries at 2,000ms
SELECT /*+ MAX_EXECUTION_TIME(2000) */ * FROM orders WHERE tenant_id = ?;`
    },
    pitfalls: "Don't forget noisy neighbors in **shared caches**! If Tenant A scans 10 million cold items into Redis LRU, it evicts Tenant B's hot working set—enforce keyspace quotas or prefix-based cache admission.",
    rubric: ["Per-tenant rate & concurrency limits (keyed by tenant_id, not global)", "Bulkhead pools / Tiered Silo Target Groups + Shuffle Sharding math", "Async queue fairness (SQS MessageGroupId) & MySQL MAX_EXECUTION_TIME bounds"]
  },
  {
    id: 40,
    chapter: 4,
    q: "How would you implement graceful backend server shutdown without losing active requests?",
    concept: "Connection draining",
    layer: "Deployment & Ops",
    stacks: ["Node.js", "Python", "AWS"],
    simPreset: "draining",
    tldr: "Coordinate a 4-stage graceful drain handshake between AWS ALB (`deregistration_delay`) and your container (`SIGTERM`): (1) ALB stops sending new requests, (2) `/readyz` returns `503` while the server sleeps ~5s to absorb any racing in-flight packets, (3) `server.close()` waits for active HTTP/MySQL transactions to finish, and (4) DB/Redis pools close cleanly before `SIGKILL`.",
    flow: "Deploy/Scale-In ──▶ 1. ALB Deregisters Target ──▶ 2. SIGTERM: /readyz=503 + 5s race sleep ──▶ 3. Drain active reqs ──▶ 4. Close MySQL pool & exit(0)",
    howItWorks: [
      "The classic race condition (why deployments still throw 502s!): When ECS/Kubernetes sends `SIGTERM` at `t=0`, ALB nodes take **2–5 seconds** to propagate the target removal across all AZ load balancer nodes. If Node calls `server.close()` immediately at `t=0`, requests arriving at `t=1.2s` get `Connection Refused` (`502`)!",
      "The zero-502 sequence: On `SIGTERM`, flip `isShuttingDown = true` (making `/readyz` return `503`), **keep accepting sockets for 5 seconds** (`preStop` sleep), *then* call `server.close()`, await in-flight handlers, close `mysqlPool.end()`, and exit.",
      "Timeout alignment hierarchy: `App Drain Timeout (25s) < Container stopTimeout / terminationGracePeriodSeconds (35s) <= ALB deregistration_delay (45s)`."
    ],
    stackExample: {
      title: "Node.js Zero-Downtime SIGTERM Drain Handler (Eliminates Deploy 502s!)",
      code: `let shuttingDown = false;
app.get("/readyz", (req, res) => res.status(shuttingDown ? 503 : 200).json({ ready: !shuttingDown }));

process.on("SIGTERM", async () => {
  shuttingDown = true;
  // 1. Wait 5s so all AWS ALB nodes stop routing new requests before closing socket!
  await new Promise((r) => setTimeout(r, 5000));

  // 2. Stop accepting new connections; finish active HTTP requests (max 25s safety timer)
  server.close(async () => {
    await mysqlPool.end();
    await redisClient.quit();
    process.exit(0);
  });
  setTimeout(() => process.exit(1), 25_000).unref();
});`
    },
    pitfalls: "Running `CMD node server.js` inside a shell wrapper (`sh -c 'node server.js'`) or broken `npm start` script swallows `SIGTERM` because PID 1 (`sh`) doesn't forward signals! Always use exec-form `CMD [\"node\", \"server.js\"]` (or `tini`/`dumb-init`).",
    rubric: ["Explain the 2-5s LB propagation race condition on SIGTERM (preStop sleep)", "Step-by-step sequence: fail /readyz -> sleep 5s -> server.close() -> close DB pools -> exit(0)", "Align timeouts (App < Container stopTimeout < ALB deregistration_delay) & PID 1 signal forwarding"]
  },
  {
    id: 41,
    chapter: 5,
    q: "A client retries a request because of a timeout, but the original request was already processed. How would you prevent duplicate transactions?",
    concept: "Idempotency",
    layer: "State & MySQL",
    stacks: ["React", "Python", "Node.js", "MySQL", "Redis"],
    simPreset: "server-crash",
    tldr: "Require a client-generated `Idempotency-Key` (UUIDv4) header on every mutating `POST`/`PATCH`. Persist `(user_id, idempotency_key, request_hash)` atomically inside the **same MySQL ACID transaction** as the business mutation: if a retry arrives while in-progress return `409 Conflict` (retry shortly), and if already committed replay the stored response verbatim without re-executing.",
    flow: "React Retry (same Idempotency-Key) ──▶ API checks MySQL UNIQUE(user_id, key) ──▶ Found COMMITTED! ──▶ Replays cached 200 JSON (0 duplicate charge)",
    howItWorks: [
      "Client contract: React generates ONE UUID when the user opens/clicks the checkout form—and reuses that exact UUID across every network timeout retry of that purchase.",
      "Atomic single-DB transaction: Storing the idempotency record in the *same* MySQL InnoDB transaction as `INSERT INTO orders` guarantees you never commit the order without committing the idempotency key!",
      "Payload fingerprint check: Hash the request body (`sha256(body)`). If a buggy client accidentally reuses an old `Idempotency-Key` with a *different* cart amount, reject with `422 Unprocessable Entity`.",
      "TTL cleanup: Partition or purge idempotency keys after 24–72 hours once retry windows expire."
    ],
    stackExample: {
      title: "Python FastAPI + MySQL Atomic Idempotency Key Middleware Pattern",
      code: `# Atomic INSERT IGNORE / ON DUPLICATE check inside InnoDB transaction
async with mysql_pool.acquire() as conn:
    async with conn.cursor() as cur:
        await conn.begin()
        inserted = await cur.execute(
            """INSERT IGNORE INTO idempotency_keys (user_id, idem_key, req_hash, status)
               VALUES (%s, %s, %s, 'IN_PROGRESS')""",
            (user_id, idem_key, req_sha256)
        )
        if inserted == 0:  # Already seen! Fetch existing row
            await conn.rollback()
            row = await fetch_existing_key(cur, user_id, idem_key)
            if row["req_hash"] != req_sha256:
                raise HTTPException(422, "Idempotency-Key reused with different payload")
            if row["status"] == "IN_PROGRESS":
                raise HTTPException(409, "Original request still executing; retry in 2s")
            return JSONResponse(status_code=row["http_code"], content=json.loads(row["body"]))
        # First execution: insert order + update idempotency_keys.body in ONE commit!
        order = await create_order_sql(cur, payload)
        await save_idem_response(cur, user_id, idem_key, 201, order)
        await conn.commit()`
    },
    pitfalls: "Don't check Redis first and write MySQL second without atomic locking (`SET key NX EX 60`): two concurrent retries arriving 2ms apart on Server 1 and Server 2 will both read 'not found' (TOCTOU race) unless a `UNIQUE` key or atomic `NX` lock arbitrates them!",
    rubric: ["Client generates UUID Idempotency-Key per intent (not per HTTP attempt)", "Atomic UNIQUE lock + commit inside same MySQL transaction", "Handle 3 states: New (execute), In-Progress (409 lock), Completed (replay cached response + verify payload hash)"]
  },
  {
    id: 42,
    chapter: 5,
    q: "The load balancer sends requests to different servers, but users lose their shopping carts. How would you solve this?",
    concept: "Distributed session management",
    layer: "State & MySQL",
    stacks: ["React", "Node.js", "Redis", "MySQL"],
    simPreset: "sticky-failover",
    tldr: "Move shopping cart state out of local server RAM into **Amazon ElastiCache for Redis** (fast sub-millisecond reads/writes with 7–30 day TTL for guest + logged-in carts) backed by asynchronous or checkout-time persistence into **RDS MySQL** so carts survive server restarts, autoscaling scale-in, and cross-device login.",
    flow: "React Add-to-Cart ──▶ ALB (any server S1/S2/S3) ──▶ Redis Hash `cart:{userId}` (0.5ms) ──▶ Periodic/Login sync to MySQL `carts` table",
    howItWorks: [
      "Root cause: Storing `carts[sessionId]` inside a Node.js global `Map` or local `/tmp` disk breaks the moment Round Robin routes request #2 to another instance.",
      "Redis Hash data structure: Store each cart as `HSET cart:u_1042 sku_88 2` (`HINCRBY` makes concurrent '+1 quantity' clicks from two browser tabs atomic with zero lost updates!).",
      "Guest-to-Authenticated merge: Key anonymous carts by a signed `cart_token` cookie (`cart:guest_abc`), then atomically merge items into `cart:user_1042` + MySQL when the user signs in on mobile or desktop.",
      "Why not sticky sessions alone? Even with ALB sticky cookies, deploying new code or scaling in an EC2 server wipes every active shopper's cart—directly hurting checkout conversion!"
    ],
    stackExample: {
      title: "Node.js + Redis Hash Atomic Cart Operations (Stateless across all Servers)",
      code: `// Any Node.js replica (S1, S2, ..., S50) reads and mutates the exact same cart atomically
app.post("/api/cart/items", async (req, res) => {
  const { sku, deltaQty } = req.body;
  const cartKey = \`cart:\${req.user?.id ?? req.cookies.guest_id}\`;
  const newQty = await redis.hIncrBy(cartKey, sku, deltaQty);
  if (newQty <= 0) await redis.hDel(cartKey, sku);
  await redis.expire(cartKey, 60 * 60 * 24 * 14); // 14-day rolling TTL
  const fullCart = await redis.hGetAll(cartKey);
  res.json({ items: fullCart });
});`
    },
    pitfalls: "Never store final trusted prices inside the client cookie/localStorage or stale cart cache—store only `(sku, quantity)` in the cart and re-validate live price & stock against MySQL/catalog at checkout!",
    rubric: ["Externalize state from server RAM to Multi-AZ ElastiCache Redis", "Use Redis Hash (HINCRBY) for atomic item updates + MySQL durability for cross-device persistence", "Re-validate authoritative price & inventory at checkout"]
  },
  {
    id: 43,
    chapter: 5,
    q: "One backend server receives significantly more requests than others. What could be the reason?",
    concept: "Load imbalance",
    layer: "ALB / NLB",
    stacks: ["AWS", "Node.js", "Python"],
    simPreset: "weighted",
    tldr: "Six common culprits cause skewed load: (1) **L4 TCP/HTTP2 connection pinning** from a few chatty proxy/microservice callers reusing persistent connections, (2) **Sticky sessions / IP-hash** with thousands of users behind one corporate/carrier NAT IP, (3) **Cross-Zone Load Balancing disabled** with uneven instances per AZ, (4) **Fast-failing server vacuuming Least Connections**, (5) **Mismatched target weights**, or (6) **Long-lived WebSockets** accumulated before scale-out.",
    flow: "Top Suspects: 1. L4 gRPC/HTTP2 Connection Pinning | 2. Sticky Cookie / Carrier NAT IP Hash | 3. Cross-Zone OFF (1 node in AZ-a vs 4 in AZ-b) | 4. Fast-500 on Least-Conn",
    howItWorks: [
      "Case 1 — Internal gRPC / HTTP/2 over L4 NLB: gRPC multiplexes all RPCs over 1 TCP connection. An L4 NLB pins that TCP connection to Server 1 forever! Fix: Use an L7 gRPC-aware ALB/Envoy proxy or client-side DNS headless load balancing.",
      "Case 2 — Cross-Zone Load Balancing OFF (NLB default!): Suppose Route 53 splits traffic 50/50 between AZ-a and AZ-b, but AZ-a has **1 EC2 instance** while AZ-b has **4 EC2 instances**. Without cross-zone LB, AZ-a's single server takes **50% of total traffic** (4× overload vs AZ-b's 12.5% each)!",
      "Case 3 — Fast error magnet: Under Least Connections, a half-broken node returning `500` in 0.5ms always looks 'least busy' and attracts disproportionate traffic."
    ],
    stackExample: {
      title: "Diagnostic Math: Cross-Zone Load Balancing OFF Skew Example",
      code: `# AWS NLB defaults to cross_zone_load_balancing = FALSE!
# Route 53 splits DNS 50% AZ-1a / 50% AZ-1b:
#   AZ-1a: [ Server-1 ]                      ──▶ Server-1 gets 50.0% of ALL traffic! (HOT!)
#   AZ-1b: [ Server-2, Server-3, Server-4, Server-5 ] ──▶ Each gets 12.5% of traffic!
# Fix: Balance ASG evenly across AZs OR enable cross_zone.load_balancing.enabled = true`
    },
    pitfalls: "Also check if someone left a **direct internal IP or old DNS A-record** hardcoded in a batch job or mobile SDK bypassing the load balancer completely and hammering `10.0.1.14` directly!",
    rubric: ["L4 persistent TCP/gRPC/WebSocket pinning vs L7 request balancing", "Sticky sessions / Carrier NAT IP-hash skew", "Cross-Zone Load Balancing disabled with uneven AZ instance counts + Fast-500 Least-Connections trap"]
  },
  {
    id: 44,
    chapter: 5,
    q: "Your application experiences cascading failures during a traffic spike. How would you prevent them?",
    concept: "Circuit breaker and bulkhead",
    layer: "Node & Python Compute",
    stacks: ["Node.js", "Python", "AWS", "Redis"],
    simPreset: "flash-sale",
    tldr: "Contain failure blast radius with four interlocking guards: (1) **Strict Timeouts + Retry Budgets** (no infinite hangs or retry amplification), (2) **Circuit Breakers** (trip open when downstream error/timeout rate >50%, failing fast in <1ms with fallback), (3) **Bulkheads** (separate thread/connection pools per downstream dependency), and (4) **Load Shedding** at ingress.",
    flow: "Recommendations Service Slows (4s) ──▶ Isolated Bulkhead Pool (max 15 conns) + Circuit Breaker OPENS ──▶ Returns fallback list; Checkout Pool stays 100% healthy!",
    howItWorks: [
      "Anatomy of a cascade: Downstream Service C (say, ML Recommendations) slows down → Service B's 200 worker threads all block waiting on C → Service B stops answering `/checkout` → Clients retry 3× → Load triples to 300% → Entire platform goes dark because of a non-critical widget!",
      "Bulkhead isolation: Give Recommendations its own bounded HTTP agent / pool (`maxSockets: 15`, `timeout: 400ms`). Even if C hangs completely, 185/200 capacity remains dedicated to Login & Checkout.",
      "Circuit Breaker state machine: `CLOSED` (normal) → failure threshold exceeded → `OPEN` (instant fallback for 15s, giving C breathing room to recover!) → `HALF-OPEN` (let 1 probe request test C; close if green, reopen if red).",
      "Retry discipline: Limit retries to max 1–2 with exponential backoff + full jitter, and enforce a global **Retry Budget** (never let retries exceed 10% of normal request volume)."
    ],
    stackExample: {
      title: "Node.js Circuit Breaker + Timeout + Graceful Fallback around Python ML Service",
      code: `import CircuitBreaker from "opossum";

const mlRecsBreaker = new CircuitBreaker(fetchPythonRecommendations, {
  timeout: 450,                  // Hard 450ms SLA budget—never hang checkout page!
  errorThresholdPercentage: 50,  // Open circuit if >=50% fail/timeout
  resetTimeout: 15_000,          // Wait 15s before HALF-OPEN single probe
  volumeThreshold: 10
});
mlRecsBreaker.fallback(() => ({ items: TOP_CACHED_BESTSELLERS, fallback: true }));`
    },
    pitfalls: "Uncontrolled retries across 3 microservice hops multiply exponentially: `3 retries at React × 3 at Node × 3 at Python = 27× traffic amplification` hitting a struggling MySQL database! Retry at **one** layer only (usually the immediate caller with a retry budget).",
    rubric: ["Explain how retry storms + thread exhaustion create cascading collapse", "Circuit Breaker states (Closed -> Open -> Half-Open) with degraded fallback", "Bulkhead resource pools + strict timeouts + single-layer jittered retry budget"]
  },
  {
    id: 45,
    chapter: 5,
    q: "A backend server becomes unhealthy but continues receiving traffic. What would you investigate?",
    concept: "Health-check design",
    layer: "Node & Python Compute",
    stacks: ["AWS", "Node.js", "Python"],
    simPreset: "slow-server",
    tldr: "Check four probable causes: (1) **Shallow false-positive `/healthz`** returning hardcoded `200 OK` while the app's worker pool, disk, or critical auth secret is dead, (2) **AWS ALB Fail-Open mode** triggered because *every* server failed health checks, (3) **Persistent keep-alive / WebSocket connections** still open on an L4 NLB, or (4) **Lenient health-check matcher/thresholds** (e.g., matching `200-499` so `404`/`401` counts as healthy!).",
    flow: "Audit: 1. Is /healthz returning 200 while workers are deadlocked? | 2. Are 0/N targets healthy (ALB Fail-Open)? | 3. Matcher 200-499? | 4. Long Interval x Threshold?",
    howItWorks: [
      "1. Shallow `/healthz` lie: If NGINX sidecar answers `/healthz` with static `200 OK` while the upstream Python/Gunicorn process behind it OOM-crashed, ALB thinks the pod is 100% healthy and sends live user traffic into `502`s!",
      "2. ALB Fail-Open surprise: Check CloudWatch `HealthyHostCount`! If `HealthyHostCount == 0`, AWS ALB enters fail-open and sends traffic to *all* unhealthy servers anyway.",
      "3. Misconfigured HTTP status matcher: Someone set Target Group success codes to `200-499`, so an app returning `404 Not Found` or `403` on `/healthz` is marked healthy.",
      "4. Long eviction window or DNS bypass: `Interval=30s × UnhealthyThreshold=5` takes **2.5 minutes** to stop routing; or clients are hitting a stale Elastic IP / cached DNS bypassing the LB."
    ],
    stackExample: {
      title: "AWS CLI Diagnostic Commands to Catch Why an Unhealthy Target Still Gets Traffic",
      code: `# 1. Inspect actual per-target health state & reason code (e.g. Target.FailedHealthChecks vs Fail-Open)
aws elbv2 describe-target-health --target-group-arn $TG_ARN

# 2. Verify HealthCheckPath, Matcher (must be strictly HttpCode=200), Interval & Threshold
aws elbv2 describe-target-groups --target-group-arns $TG_ARN \\
  --query "TargetGroups[0].{Path:HealthCheckPath,Matcher:Matcher,Interval:HealthCheckIntervalSeconds,Unhealthy:UnhealthyThresholdCount}"`
    },
    pitfalls: "Never serve `/healthz` from a separate port/thread or reverse-proxy static rule that doesn't actually traverse the real application event loop / worker pool serving customer traffic!",
    rubric: ["Shallow health check (sidecar/separate thread returning 200 while real workers are deadlocked)", "AWS ALB Fail-Open mode when HealthyHostCount == 0", "Broad status matcher (200-499), long threshold window, or L4 persistent sockets"]
  },
  {
    id: 46,
    chapter: 5,
    q: "Your application needs sticky sessions, but one server fails. What happens to user sessions?",
    concept: "Session persistence and recovery",
    layer: "State & MySQL",
    stacks: ["AWS", "Node.js", "Redis"],
    simPreset: "sticky-failover",
    tldr: "The load balancer detects the dead server and automatically re-routes those pinned users to a healthy server and issues a new sticky cookie—**however**, if session data lived only in the dead server's RAM, all those users lose their in-memory state. Backing sticky sessions with **ElastiCache Redis replication** (or client-state snapshots) preserves both affinity performance *and* seamless zero-loss failover!",
    flow: "User pinned to S1 ──▶ S1 Crashes ──▶ ALB re-binds cookie to S2 ──▶ S2 loads warm session backup from ElastiCache Redis (User never notices!)",
    howItWorks: [
      "Why combine Sticky Sessions + Redis? Sometimes apps legitimately want stickiness for **local L1 memory caching** (e.g., warm stateful gaming room, ML conversation context in GPU/RAM, or legacy stateful library) to avoid serializing 5 MB on every click—while still writing checkpoints to Redis.",
      "What ALB does on crash: Once S1 fails health checks, ALB ignores the old `AWSALB` target hash pointing to S1, picks healthy S2, and overwrites `Set-Cookie: AWSALB=<S2>` on the response.",
      "Zero-loss recovery pattern (Write-Through L1 + L2): Keep hot object in S1's local RAM (`L1`, 0ms) for speed, write-through mutations asynchronously/atomically to Redis (`L2`, Multi-AZ). When S1 dies, S2 experiences one 1ms L1 cache miss, hydrates from Redis L2, and resumes!"
    ],
    stackExample: {
      title: "Node.js L1 Local RAM + L2 Redis Write-Through Pattern for Stateful Sticky Apps",
      code: `const localL1 = new Map(); // Ultra-fast in-memory state while sticky cookie holds

async function getSessionState(sessionId) {
  if (localL1.has(sessionId)) return localL1.get(sessionId); // 0ms hit on pinned node
  // Failover path: S1 crashed -> ALB moved user to S2 -> S2 hydrates seamlessly from Redis!
  const raw = await redis.get(\`state:\${sessionId}\`);
  const hydrated = raw ? JSON.parse(raw) : createInitialState();
  localL1.set(sessionId, hydrated);
  return hydrated;
}`
    },
    pitfalls: "Beware stale L1 cache if stickiness breaks temporarily (e.g., two concurrent requests during rolling deploy hit S1 and S2): include a monotonic `version` counter or invalidate L1 via Redis Client-Side Caching / Pub/Sub.",
    rubric: ["ALB automatically re-routes pinned user to healthy server & re-issues cookie", "Pure in-memory state is lost unless backed by L2 Redis / replicated session store", "Explain L1 local memory + L2 Redis write-through hybrid when stickiness is required"]
  },
  {
    id: 47,
    chapter: 5,
    q: "How would you prevent a thundering herd problem when multiple servers restart simultaneously?",
    concept: "Cache stampede",
    layer: "State & MySQL",
    stacks: ["Python", "Node.js", "Redis", "MySQL"],
    simPreset: "flash-sale",
    tldr: "Prevent simultaneous cold-boot and cache-expiry stampedes with four techniques: (1) **Request Coalescing / Singleflight** (1 query computes the miss while 999 concurrent callers await the same promise/lock), (2) **Jittered Cache TTLs** (`TTL = 300s + random(0..60s)`), (3) **Stale-While-Revalidate / Probabilistic Early Refresh** before keys expire, and (4) **Rolling restarts + ALB Slow-Start** instead of simultaneous fleet reboots.",
    flow: "Hot Key Expires at 12:00:00 (5,000 concurrent reqs)\n ❌ Stampede: 5,000 identical heavy SQL queries crush MySQL!\n ✓ Singleflight + Stale-While-Revalidate: 1 leader refreshes MySQL; 4,999 get stale/coalesced result in 1ms!",
    howItWorks: [
      "Two flavours of thundering herd: (A) A celebrity/homepage Redis key expires at `t=300.000s` and 5,000 requests all get `nil` simultaneously and hit MySQL; (B) 30 app servers restart together after an outage, all with cold local caches and simultaneous DB pool handshakes.",
      "Singleflight (In-process + Distributed Redis Lock): Inside each Node/Python server, deduplicate concurrent misses for the same key into ONE shared `Promise`/`Future`. Across servers, acquire `SET lock:homepage 1 NX PX 3000` so only 1 server hits MySQL!",
      "Soft TTL + Hard TTL (Logical Expiration): Store `{ data, softExpireAt: +5m }` with Redis hard `EX 30m`. When `now > softExpireAt`, 1 background worker refreshes MySQL while everyone else keeps reading the slightly stale cached value with **0ms wait**!",
      "Staggered startups: Add random jitter (`0–10s`) to background connection/cron initialization and roll deployments in batches (max 20% unavailable)."
    ],
    stackExample: {
      title: "Node.js Singleflight Request Coalescing + Jittered TTL (Stops Cache Stampede Cold)",
      code: `const inflight = new Map(); // key -> shared Promise across thousands of concurrent callers

export async function getCachedOrCompute(key, baseTtlSec, loaderFn) {
  const hit = await redis.get(key);
  if (hit) return JSON.parse(hit);

  if (inflight.has(key)) return inflight.get(key); // 999 callers piggyback on 1 MySQL query!

  const promise = (async () => {
    const fresh = await loaderFn();
    const jitter = Math.floor(Math.random() * 60); // prevent synchronized mass expiry
    await redis.setEx(key, baseTtlSec + jitter, JSON.stringify(fresh));
    return fresh;
  })().finally(() => inflight.delete(key));

  inflight.set(key, promise);
  return promise;
}`
    },
    pitfalls: "Don't forget **Negative Caching**! If an attacker or broken link requests `product_id = 99999999` (which doesn't exist in MySQL), `loaderFn()` returns `null`—if you don't cache `NOT_FOUND` for 30–60s, every single request bypasses Redis and hammers MySQL!",
    rubric: ["Request coalescing / Singleflight + Distributed Redis mutex lock", "TTL jitter + Stale-While-Revalidate (soft vs hard TTL)", "Staggered rolling restarts, ALB slow-start, and Negative Caching for missing keys"]
  },
  {
    id: 48,
    chapter: 5,
    q: "Your load balancer distributes traffic correctly, but database connections are exhausted. What would you do?",
    concept: "Connection pooling",
    layer: "State & MySQL",
    stacks: ["MySQL", "AWS", "Node.js", "Python"],
    simPreset: "flash-sale",
    tldr: "Fix the `N_instances × pool_size > max_connections` math by inserting **Amazon RDS Proxy** (or ProxySQL) for transaction-level connection multiplexing, right-sizing each app container's local pool (`5–15` connections instead of `100`), offloading read queries to **MySQL Read Replicas + ElastiCache Redis**, and eliminating long transactions holding connections idle during external HTTP calls!",
    flow: "80 Autoscaled Node/Python Tasks (80 × 20 = 1,600 conns) ──▶ [ AWS RDS Proxy Multiplexer ] ──▶ 180 Warm MySQL Primary Connections (Zero `Too many connections`!)",
    howItWorks: [
      "The Autoscaling DB trap: Your ASG scales smoothly from 10 to 80 Node/Python containers during peak traffic. Each container opens a pool of 25 sockets → `80 × 25 = 2,000 connections`, blowing past RDS MySQL's `max_connections = 1,000` (`ER_CON_COUNT_ERROR: Too many connections`)!",
      "Transaction multiplexing (RDS Proxy / ProxySQL): Thousands of idle client connections share a compact pool of warm backend MySQL threads, borrowing a physical DB connection ONLY for the 3ms duration of an active SQL statement/transaction.",
      "Never hold a transaction across network I/O: A classic bug is `BEGIN` → `await stripe.charge()` (takes 900ms!) → `COMMIT`. That single anti-pattern reduces DB connection throughput by **300×**!",
      "Read/Write Split: Send 85% read queries to Read Replicas and hot lookups to Redis so the Primary pool handles pure writes."
    ],
    stackExample: {
      title: "Node.js mysql2 Bounded Pool + Anti-Pattern Fix (Never Hold Conn Across HTTP!)",
      code: `// 1. Bounded app pool pointing to AWS RDS Proxy endpoint (not raw instance endpoint)
const pool = mysql.createPool({
  host: process.env.RDS_PROXY_ENDPOINT,
  connectionLimit: 10,     // Keep tight! 16 CPU cores on MySQL run fastest at ~64-150 active threads
  queueLimit: 200,         // Fail fast if 200 callers queue rather than OOMing Node
  connectTimeout: 3000
});

// 2. NEVER hold a DB transaction open while calling Stripe / S3 / LLM APIs!
//    BAD:  BEGIN -> SELECT FOR UPDATE -> await fetch("https://api.stripe.com/...") -> COMMIT
//    GOOD: Reserve state in quick 2ms COMMIT -> call Stripe outside DB -> finalize in quick 2ms COMMIT`
    },
    pitfalls: "Simply raising MySQL `max_connections = 10000` makes performance *worse*: each MySQL thread allocates per-connection buffers and causes massive OS context-switching & mutex contention inside InnoDB!",
    rubric: ["Do the N_servers * pool_size > max_connections math", "Deploy RDS Proxy / ProxySQL for transaction-level multiplexing + shrink per-app pool size", "Never hold DB transactions open during external network calls + offload reads to Redis/Replicas"]
  },
  {
    id: 49,
    chapter: 5,
    q: "Your application is deployed across multiple cloud providers. How would you distribute traffic?",
    concept: "Multi-cloud load balancing",
    layer: "Edge & DNS",
    stacks: ["AWS", "NGINX", "MySQL"],
    simPreset: "geo-routing",
    tldr: "Place a cloud-agnostic edge/DNS control plane (Cloudflare Load Balancing / NS1 / Akamai, or redundant dual-provider Authoritative DNS) in front of standardized ingress proxies (**Envoy / NGINX / Kubernetes Gateway API**) running in both AWS and GCP/Azure, routing via health-checked Weighted / Latency steering while avoiding synchronous cross-cloud database chatter.",
    flow: "Cloud-Neutral Edge DNS / Anycast (Cloudflare / NS1)\n ├── 70% / Health OK ──▶ AWS ALB ──▶ EKS (Envoy + Node/Python + Local Aurora/MySQL)\n └── 30% / Failover  ──▶ GCP GLB ──▶ GKE (Envoy + Node/Python + Async Replicated/CockroachDB)",
    howItWorks: [
      "Neutral front door: Never host your sole authoritative DNS inside AWS Route 53 if your goal is surviving a full AWS control-plane outage! Use an independent edge network (Cloudflare Anycast / NS1) or dual-DNS delegation.",
      "Portable L7 layer: Standardize L7 routing rules, mTLS, and canary configs on **Envoy / Istio / NGINX** so you don't maintain totally incompatible AWS ALB vs GCP URL-Map rule dialects.",
      "Data architecture (the hardest 90% of multi-cloud!): Cross-cloud egress bandwidth is expensive ($0.08–$0.12/GB) and 15–40ms+ latent. Either run **Active-Passive DR** (async CDC via Debezium/Kafka from AWS MySQL to GCP Cloud SQL) or **Geo/Tenant Partitioning** (Tenant A lives in AWS, Tenant B lives in GCP)."
    ],
    stackExample: {
      title: "Cloud-Neutral Edge Steering Policy (Active-Active Tenant/Weight Split)",
      code: `# Multi-Cloud Golden Rule: Keep every single HTTP request self-contained inside ONE cloud!
# BAD:  React -> AWS Node.js -> queries GCP MySQL over internet VPN (high latency + egress $$$!)
# GOOD: Neutral Edge routes request to AWS stack (Node + AWS Redis + AWS MySQL)
#       OR to GCP stack (Node + GCP Memorystore + GCP Cloud SQL), synced asynchronously via Kafka/CDC.`
    },
    pitfalls: "Be candid in interviews about multi-cloud trade-offs: Active-Active multi-cloud doubles DevOps complexity, IAM/security surface, and egress costs ('lowest common denominator' trap). Usually Multi-Region on one cloud gives 99.99% HA at half the complexity unless regulatory mandate (e.g., European banking DORA exit-strategy) requires multi-cloud.",
    rubric: ["Cloud-independent DNS/Anycast front door (don't put sole DNS inside the cloud you're protecting against)", "Standardize portable L7 ingress (Envoy/NGINX/K8s Gateway)", "Address data gravity, cross-cloud egress cost, and async CDC vs tenant sharding"]
  },
  {
    id: 50,
    chapter: 5,
    q: "How would you design a load-balancing architecture for a banking application requiring high availability?",
    concept: "Enterprise architecture",
    layer: "Edge & DNS",
    stacks: ["AWS", "React", "Node.js", "Python", "MySQL", "Redis"],
    simPreset: "multi-az",
    tldr: "Design a Zero-Trust, Multi-AZ + Multi-Region architecture targeting **99.99%+ availability, RPO = 0 for ledger commits, and PCI-DSS/SOC2 isolation**: Route 53 + AWS Shield Advanced/WAF → Global Accelerator → External ALB (TLS 1.3) → API Gateway/Auth Tier → Internal mTLS Envoy/ALB → Isolated Payment Ledger Service (Python/Java) → RDS Proxy → Synchronous Multi-AZ Ledger DB + Cross-Region Warm Standby, with strict end-to-end Idempotency Keys and double-entry immutable ledger tables.",
    flow: "Client ──TLS 1.3──▶ Shield/WAF + Global Accelerator ──▶ Public ALB ──▶ Auth/API Tier ──mTLS──▶ Internal ALB ──▶ Payment Core ──▶ Sync Multi-AZ Ledger DB (RPO=0)",
    howItWorks: [
      "1. Multi-tier defense & mTLS: Separate External Edge LB (DDoS Shield Advanced, WAF, TLS 1.3 termination, rate limiting) from Internal East-West LBs enforcing **mutual TLS (mTLS)** and short-lived SPIFFE/IAM identities between services.",
      "2. Financial correctness (RPO = 0): Within the primary region, ledger writes commit synchronously across 3 AZs (`InnoDB` Multi-AZ / Aurora quorum) using **double-entry immutable journal rows** + mandatory `Idempotency-Key`s. Never rely on async eventual consistency for account balance debits!",
      "3. Bulkhead Cell Architecture: Isolate Core Transfers/Payments into dedicated cellular Target Groups + DB pools so a spike on 'Download Annual PDF Statement' or 'Marketing Offers' can physically never impact money movement.",
      "4. Audited Zero-Downtime Operations: Blue-Green/Canary rollouts with automated rollback, HSM/KMS envelope encryption, immutable audit logs (WORM S3 Object Lock), and quarterly automated regional failover drills."
    ],
    stackExample: {
      title: "Banking Double-Entry Idempotent Transfer Transaction (MySQL Serializable/Row-Lock)",
      code: `-- Lock accounts in deterministic ascending ID order to prevent deadlocks!
START TRANSACTION;
  INSERT INTO idempotency_log (idem_key, actor_id) VALUES ('uuid-91a...', 402); -- fails fast on retry!
  SELECT balance_cents FROM accounts WHERE id IN (101, 899) ORDER BY id FOR UPDATE;
  -- Verify balance_cents >= 50000 in app, then write immutable double-entry ledger lines:
  INSERT INTO ledger_entries (tx_id, account_id, direction, amount_cents) VALUES
    ('tx_77', 101, 'DEBIT',  50000),
    ('tx_77', 899, 'CREDIT', 50000);
  UPDATE accounts SET balance_cents = balance_cents - 50000 WHERE id = 101;
  UPDATE accounts SET balance_cents = balance_cents + 50000 WHERE id = 899;
COMMIT;`
    },
    pitfalls: "Locking Account A then Account B while a reverse transfer locks Account B then Account A causes classic MySQL deadlocks under load—always lock account rows in **sorted ascending `account_id` order**!",
    rubric: ["Layered ingress (Shield/WAF -> Public LB -> Internal mTLS LB -> Cellular Bulkheads)", "RPO=0 synchronous Multi-AZ quorum + Multi-Region DR + deterministic row locking / double-entry ledger", "Mandatory Idempotency-Keys, PCI end-to-end encryption, and immutable WORM audit trail"]
  },
  {
    id: 51,
    chapter: 6,
    q: "How would you distribute traffic across multiple EC2 instances?",
    concept: "Application Load Balancer",
    layer: "ALB / NLB",
    stacks: ["AWS", "Node.js", "React"],
    simPreset: "round-robin",
    tldr: "Provision an internet-facing **AWS Application Load Balancer (ALB)** across at least two public subnets, register your private-subnet EC2 instances into an **ALB Target Group** on port 3000 with HTTP `/healthz` checks, lock EC2 Security Groups to accept port 3000 *only* from the ALB Security Group, and point Route 53 via an `A (Alias)` record to the ALB.",
    flow: "Route 53 (A-Alias) ──▶ AWS ALB (sg-alb, Public Subnets) ──▶ Target Group (/healthz) ──▶ EC2 Node.js Fleet (sg-app allows 3000 from sg-alb, Private Subnets)",
    howItWorks: [
      "Three core ALB objects: **Load Balancer** (entry point across AZs) → **Listener** (`HTTPS:443` checking rules & ACM cert) → **Target Group** (health-checked pool of EC2 instance IDs or container IPs).",
      "Route 53 Alias advantage: Unlike standard CNAMEs, a Route 53 `Alias` record works at the zone apex (`example.com`), costs $0 for Route 53 queries to AWS ELBs, and tracks dynamic ALB IP scaling automatically.",
      "Private EC2 security: EC2 instances have NO public IPv4 addresses—eliminating direct internet attack surface while outbound package/API updates route via per-AZ NAT Gateways (or VPC Endpoints)."
    ],
    stackExample: {
      title: "AWS CLI — Create Target Group, Register EC2s & Attach HTTPS Listener",
      code: `aws elbv2 create-target-group --name prod-node-tg --protocol HTTP --port 3000 \\
  --vpc-id vpc-0abc123 --health-check-path /healthz --health-check-interval-seconds 10 \\
  --healthy-threshold-count 2 --unhealthy-threshold-count 2

aws elbv2 create-listener --load-balancer-arn $ALB_ARN --protocol HTTPS --port 443 \\
  --certificates CertificateArn=$ACM_CERT_ARN \\
  --default-actions Type=forward,TargetGroupArn=$TG_ARN`
    },
    pitfalls: "Prefer `target-type = ip` when mixing EC2, ECS Fargate, or EKS pods so ALB sends packets straight to container ENI IPs without an extra NodePort hop!",
    rubric: ["ALB Listener (HTTPS:443 + ACM) -> Target Group (/healthz) -> Private-subnet EC2s", "Security Group chaining (sg-ec2 allows port 3000 strictly from sg-alb)", "Route 53 A-Alias record pointing to ALB DNS name"]
  },
  {
    id: 52,
    chapter: 6,
    q: "How would you automatically add EC2 instances when traffic increases?",
    concept: "Auto Scaling Group",
    layer: "Deployment & Ops",
    stacks: ["AWS", "Node.js", "Python"],
    simPreset: "flash-sale",
    tldr: "Place the EC2 fleet in an **AWS Auto Scaling Group (ASG)** backed by a Launch Template (pre-baked AMI) and linked directly to your ALB Target Group. Configure a **Target Tracking Scaling Policy** (e.g., maintain `ALBRequestCountPerTarget = 600` or `Average CPU = 55%`) between `MinSize` (Multi-AZ baseline) and `MaxSize` (cost/DB ceiling).",
    flow: "Traffic Rises ──▶ ALBRequestCountPerTarget > 600 ──▶ CloudWatch Alarm ──▶ ASG launches Launch-Template EC2 ──▶ Auto-registers in ALB Target Group",
    howItWorks: [
      "Launch Template best practice: Bake Node.js/Python runtime, dependencies, and app artifact into an immutable AMI (via Packer / EC2 Image Builder) so new instances boot in ~25s without fragile internet downloads.",
      "Seamless ALB integration: Attaching `target_group_arns` on the ASG means newly launched EC2s automatically register with the ALB, pass `/healthz` probes before taking traffic, and drain cleanly via deregistration delay on scale-in.",
      "Choosing the right metric: Use `ALBRequestCountPerTarget` for request/I/O-driven web tiers, `ASGAverageCPUUtilization` for compute-bound Python tiers, and custom SQS `BacklogPerInstance` for queue workers."
    ],
    stackExample: {
      title: "AWS ASG Target Tracking Policy JSON (Maintain 600 RPS per EC2 Instance)",
      code: `{
  "PredefinedMetricSpecification": {
    "PredefinedMetricType": "ALBRequestCountPerTarget",
    "ResourceLabel": "app/prod-alb/50dc6c495c0c9188/targetgroup/prod-node-tg/73e2d6bc24d8a067"
  },
  "TargetValue": 600.0,
  "ScaleOutCooldown": 45,
  "ScaleInCooldown": 300
}`
    },
    pitfalls: "Always align `MaxSize` with downstream MySQL connection capacity! Scaling EC2 to `MaxSize = 200` without RDS Proxy will crash RDS MySQL long before EC2 reaches 200 nodes.",
    rubric: ["Launch Template (golden AMI) + ASG attached to ALB Target Group", "Target Tracking policy (ALBRequestCountPerTarget or CPU ~55%) with fast scale-out / slow scale-in", "Cap MaxSize intentionally for cost guardrail and downstream DB protection"]
  },
  {
    id: 53,
    chapter: 6,
    q: "How would you distribute traffic across multiple Availability Zones?",
    concept: "ALB and Multi-AZ",
    layer: "ALB / NLB",
    stacks: ["AWS", "MySQL", "Redis"],
    simPreset: "multi-az",
    tldr: "Enable your AWS ALB across public subnets in **3 Availability Zones** (`us-east-1a`, `1b`, `1c`) and span your Auto Scaling Group across private subnets in those same 3 AZs. ALB keeps **Cross-Zone Load Balancing enabled by default** (at no cross-AZ data charge for ALB!), distributing requests evenly across every healthy EC2 instance in all 3 AZs.",
    flow: "Route 53 ──▶ [ ALB Node 1a | ALB Node 1b | ALB Node 1c ] ──(Cross-Zone Mesh ON)──▶ Even 1/6th load to each of 6 EC2s across 1a, 1b, 1c",
    howItWorks: [
      "How ALB Cross-Zone works: Each ALB node in AZ-1a, 1b, and 1c routes across *all* healthy targets in all 3 AZs—so even if a big corporate DNS resolver caches AZ-1a's ALB IP, all 6 EC2 instances across 1a/1b/1c share the work equally.",
      "ASG AZ Rebalancing: AWS Auto Scaling actively maintains balanced instance counts across enabled AZs (`AZRebalance` process). Set `MinSize` as a multiple of 3 (e.g., `MinSize = 3` or `6`) for clean symmetry.",
      "AWS Zonal Shift (ARC): During a gray single-AZ degradation in AWS (where power isn't dead, just elevated packet loss in AZ-1c), use **Amazon Route 53 Application Recovery Controller (Zonal Shift)** to drain traffic away from AZ-1c in one API call!"
    ],
    stackExample: {
      title: "AWS Zonal Shift — Evacuate a Degraded Availability Zone in Seconds",
      code: `# If telemetry shows elevated p99 latency only inside us-east-1c (gray AZ fault):
aws arc-zonal-shift start-zonal-shift \\
  --resource-identifier $ALB_ARN \\
  --away-from use1-az4 \\
  --expires-in 2h \\
  --comment "Mitigating elevated AZ-1c DB/network latency"`
    },
    pitfalls: "Subtle cost & latency trade-off at hyper-scale: while AWS ALB doesn't bill cross-AZ transfer from ALB→Target, **Target→Redis** and **Target→MySQL Read Replica** cross-AZ traffic *does* cost $0.01/GB each way and adds ~0.8ms! At massive scale, read from same-AZ Read Replicas first (`AvailabilityZone` affinity).",
    rubric: ["ALB in 3 public subnets + ASG across 3 private subnets (1a, 1b, 1c)", "ALB Cross-Zone Load Balancing ON by default (protects against DNS resolver skew & uneven AZ counts)", "Mention AWS Zonal Shift for gray AZ failures & cross-AZ DB/cache transfer awareness"]
  },
  {
    id: 54,
    chapter: 6,
    q: "How would you route traffic to different microservices based on URL paths?",
    concept: "ALB listener rules",
    layer: "ALB / NLB",
    stacks: ["AWS", "Node.js", "Python", "React"],
    simPreset: "path-routing",
    tldr: "Configure prioritized **ALB Listener Rules** on your `HTTPS:443` listener using `path-pattern` conditions (plus optional `http-request-method` or `http-header` conditions) to forward `/api/users/*` to `TG-Users-Node`, `/api/billing/*` to `TG-Billing-Python`, and `/api/ml/*` to `TG-ML-GPU`, each with its own independent health check path and autoscaling policy.",
    flow: "ALB HTTPS:443 Listener Rules:\n  [Prio 10] /api/billing/* ──▶ TG-Billing-Python  (/billing/healthz)\n  [Prio 20] /api/users/*   ──▶ TG-Users-Node      (/users/healthz)\n  [Default] /*             ──▶ TG-Web-Frontend    (/healthz)",
    howItWorks: [
      "Independent microservice lifecycle: Each microservice owns its own Target Group, ECS Service / ASG, deployment pipeline, programming language (Node.js vs Python), and health-check endpoint—zero coupling other than the shared ALB ingress.",
      "Rich rule conditions on ALB: Beyond `path-pattern` (supports `*` and `?` wildcards, up to 5 conditions per rule), you can combine `http-request-method` (e.g., route `GET /api/catalog/*` to a read-replica microservice and `POST /api/catalog/*` to an admin writer service!).",
      "Rule quotas: An ALB supports 100+ rules per listener—enough for dozens of domain-aligned services before needing an internal service mesh."
    ],
    stackExample: {
      title: "AWS CLI — Add ALB Path-Pattern Listener Rule for Python Microservice",
      code: `aws elbv2 create-rule \\
  --listener-arn $HTTPS_LISTENER_ARN \\
  --priority 10 \\
  --conditions Field=path-pattern,Values='/api/ml/*' \\
  --actions Type=forward,TargetGroupArn=$PYTHON_ML_TG_ARN`
    },
    pitfalls: "Remember rule priority order is evaluated top-down and stops on the **first match**: if someone puts `/api/*` at Priority 5 and `/api/ml/*` at Priority 10, `/api/ml/*` becomes dead unreachable code!",
    rubric: ["ALB HTTPS Listener -> Priority-ordered Rules -> Separate Target Groups per microservice", "Independent health checks, tech stacks (Node vs Python), and scaling per Target Group", "Warn about top-down first-match priority ordering (/api/ml/* must precede /api/*)"]
  },
  {
    id: 55,
    chapter: 6,
    q: "How would you distribute traffic between two application versions?",
    concept: "Weighted target groups",
    layer: "Deployment & Ops",
    stacks: ["AWS", "Node.js", "Python"],
    simPreset: "canary",
    tldr: "Register `v1` instances/tasks in `TargetGroup-Blue` and `v2` instances/tasks in `TargetGroup-Green`, then configure a single **ALB Listener Forward Action with Weighted Target Groups** (weights `0–999`, e.g., `90/10` → `50/50` → `0/100`), optionally orchestrated automatically by **AWS CodeDeploy** with CloudWatch alarm rollback.",
    flow: "ALB Forward Action ──▶ { TG-v1: weight 80, TG-v2: weight 20 } ──(CloudWatch 5xx == 0 for 10m)──▶ { TG-v1: 0, TG-v2: 100 }",
    howItWorks: [
      "Native ALB feature (no extra mesh required): A single ALB `forward` action accepts up to 5 Target Groups with integer weights from `0` to `999`. Setting weight `0` stops all new traffic to a version instantly while preserving the rule for 1-click rollback.",
      "AWS CodeDeploy ECS/EC2 Canary presets: Built-in deployment configs like `CodeDeployDefault.ECSCanary10Percent5Minutes` shift 10% to `v2`, monitor your CloudWatch `5xx` & latency alarms for 5 minutes, and either promote to 100% or roll back to `100/0` untouched.",
      "Target Group Stickiness: Enable `TargetGroupStickinessConfig` when `v1` and `v2` render subtly different UI/API payloads so an individual user stays pinned to whichever version they first hit."
    ],
    stackExample: {
      title: "AWS ECS + CodeDeploy Automated Canary Shift with CloudWatch Rollback Alarm",
      code: `# CodeDeploy AppSpec + Alarm Rollback Config
deploymentConfigName: CodeDeployDefault.ECSCanary10Percent5Minutes
autoRollbackConfiguration:
  enabled: true
  events: [DEPLOYMENT_FAILURE, DEPLOYMENT_STOP_ON_ALARM]
alarms:
  - name: prod-alb-v2-target-5xx-high
  - name: prod-alb-v2-p95-latency-breach`
    },
    pitfalls: "Monitor metrics **per Target Group** (`HTTPCode_Target_5XX_Count` filtered by `TargetGroup = tg-v2`), NOT just total ALB 5xx! At 5% canary weight, even if `v2` fails **40% of its requests**, overall ALB 5xx is only `2%` and might slip under a coarse global alarm!",
    rubric: ["Two Target Groups (v1 & v2) inside one ALB Weighted Forward Action", "Automated progressive shift + rollback via CodeDeploy & CloudWatch alarms", "Scope rollback alarms specifically to v2 Target Group metrics (not diluted global ALB rate)"]
  },
  {
    id: 56,
    chapter: 6,
    q: "How would you protect your application from malicious traffic?",
    concept: "AWS WAF",
    layer: "Edge & DNS",
    stacks: ["AWS", "React", "Node.js", "MySQL"],
    simPreset: "flash-sale",
    tldr: "Attach **AWS WAF (Web Application Firewall)** Web ACLs directly to CloudFront and/or your ALB—combining AWS Managed Rule Groups (OWASP Top 10 SQLi, XSS, Log4Shell, Known Bad Inputs, IP Reputation, Bot Control), **Rate-Based Rules** (auto-blocking IPs exceeding e.g. 500 req / 5 min on `/api/login`), Geo-blocking, and **AWS Shield** for L3/L4 DDoS absorption.",
    flow: "Internet Traffic ──▶ AWS Shield (L3/L4 SYN/UDP DDoS) ──▶ CloudFront + AWS WAF (L7 SQLi/XSS/Bot/Rate Rules) ──▶ Private-Origin ALB",
    howItWorks: [
      "Edge blocking saves money & origin capacity: Attaching AWS WAF at **CloudFront** drops malicious SQL injection scans, credential-stuffing bots, and HTTP floods at 600+ global edge PoPs *before* packets ever reach your VPC or consume ALB/Node/MySQL CPU.",
      "Prevent ALB bypass: Lock your ALB so attackers cannot bypass CloudFront + Edge WAF by hitting the ALB hostname directly! Use CloudFront VPC Origins (or inject a rotated secret custom header `X-Origin-Verify` checked by an ALB rule + restrict ALB Security Group to AWS `com.amazonaws.global.cloudfront.origin-facing` prefix list).",
      "Safe rollout workflow: Always deploy new WAF rules in **`Count` mode** first, inspect sampled requests in WAF CloudWatch/S3 logs for false positives on legitimate payloads, then flip to **`Block`**."
    ],
    stackExample: {
      title: "AWS WAF Rate-Based Credential-Stuffing Rule on /api/auth/login",
      code: `{
  "Name": "BlockLoginBruteForce",
  "Priority": 1,
  "Statement": {
    "RateBasedStatement": {
      "Limit": 100,
      "EvaluationWindowSec": 300,
      "AggregateKeyType": "IP",
      "ScopeDownStatement": {
        "ByteMatchStatement": {
          "FieldToMatch": { "UriPath": {} },
          "PositionalConstraint": "STARTS_WITH",
          "SearchString": "/api/auth/login",
          "TextTransformations": [{ "Priority": 0, "Type": "LOWERCASE" }]
        }
      }
    }
  },
  "Action": { "Block": {} }
}`
    },
    pitfalls: "WAF SQLi rules are defense-in-depth, NOT a substitute for parameterized SQL queries (`?` / `%s` placeholders in Node `mysql2` and Python)—and be careful scanning large multipart file/markdown uploads with naive SQLi rules unless scoped appropriately, or legitimate posts containing words like `'SELECT ... FROM'` get 403'd (`Count` mode catches this!).",
    rubric: ["AWS WAF Web ACL (OWASP Managed Rules + Rate-Based IP blocking + Bot Control) + AWS Shield L3/L4", "Attach at CloudFront edge AND lock ALB origin against direct bypass (CloudFront prefix list / VPC Origin)", "Deploy rules in Count mode first to audit false positives before Block mode"]
  },
  {
    id: 57,
    chapter: 6,
    q: "How would you route users to the nearest geographical region?",
    concept: "Route 53",
    layer: "Edge & DNS",
    stacks: ["AWS", "React"],
    simPreset: "geo-routing",
    tldr: "Configure **Amazon Route 53 Latency-Based Routing** records (one `A-Alias` record per deployed AWS region, e.g., `ap-south-1`, `eu-central-1`, `us-east-1`), each bound to a **Route 53 Health Check** (`EvaluateTargetHealth = true`) so users always resolve to the lowest-RTT *healthy* region and automatically fail over if their closest region goes down.",
    flow: "DNS Query api.example.com ──▶ Route 53 Anycast Resolver measures RTT table:\n  Mumbai user -> ap-south-1 ALB (19ms, Healthy ✓)  [if Unhealthy ✕ -> falls back to ap-southeast-1 Singapore 58ms!]",
    howItWorks: [
      "Latency vs Distance nuance: Fiber optic cable paths and undersea routing mean the *geographically* closest data center isn't always the fastest network path! Route 53 maintains real-world internet RTT measurements per ISP/prefix to each AWS region.",
      "Mandatory Health Check coupling: Always attach Route 53 Health Checks (or `EvaluateTargetHealth: true` on ALB Alias records) to every regional Latency record—otherwise Route 53 keeps sending Indian users to `ap-south-1` even when `ap-south-1` is completely down!",
      "Calculated Health Checks: Combine regional API probe + CloudWatch DB alarm into a Route 53 Calculated/CloudWatch Health Check so a dead regional database also evacuates DNS cleanly."
    ],
    stackExample: {
      title: "Route 53 Latency-Based Multi-Region Record Set (ap-south-1 India Primary)",
      code: `{
  "Name": "api.example.com.",
  "Type": "A",
  "SetIdentifier": "india-ap-south-1",
  "Region": "ap-south-1",
  "AliasTarget": {
    "HostedZoneId": "ZP97RAFLXTNZK",
    "DNSName": "prod-alb-mumbai-12345.ap-south-1.elb.amazonaws.com.",
    "EvaluateTargetHealth": true
  },
  "HealthCheckId": "841a9c22-4b11-4f0c-9d1a-example"
}`
    },
    pitfalls: "Keep DNS TTLs reasonable (e.g., `60s`—Route 53 Alias records to ALB automatically use `60s` TTL) so regional failover propagates in ~1 minute without excessive DNS lookup latency on every click.",
    rubric: ["Route 53 Latency-Based Routing (network RTT, better than raw physical miles)", "Couple every regional record with Route 53 Health Checks / EvaluateTargetHealth for automatic regional failover", "Note 60s DNS TTL trade-off (or Global Accelerator Anycast if <30s non-DNS failover is needed)"]
  },
  {
    id: 58,
    chapter: 6,
    q: "How would you monitor load balancer performance?",
    concept: "CloudWatch",
    layer: "Deployment & Ops",
    stacks: ["AWS", "Node.js", "Python"],
    simPreset: "slow-server",
    tldr: "Monitor the **Four Golden Signals** (Latency, Traffic, Errors, Saturation) in **Amazon CloudWatch** alongside **S3 ALB Access Logs** and **AWS X-Ray / OpenTelemetry traces**—critically distinguishing **`HTTPCode_ELB_5XX_Count`** (load balancer/connectivity failures) from **`HTTPCode_Target_5XX_Count`** (application bugs) and alerting on **P95/P99 `TargetResponseTime`** (never `Average`!).",
    flow: "ALB Telemetry:\n  1. CloudWatch Metrics (1m): P95/P99 TargetResponseTime, ELB_5XX vs Target_5XX, HealthyHostCount, RejectedConnectionCount\n  2. S3 Access Logs (every req): client_ip, target_ip, request_processing_time, target_processing_time, elb_status, target_status",
    howItWorks: [
      "The #1 AWS debugging distinction: `HTTPCode_ELB_5XX_Count` originates *from the ALB itself* (no healthy targets, backend TCP reset before headers, idle timeout). `HTTPCode_Target_5XX_Count` is an actual HTTP 500/503 response *generated by your Node/Python code*.",
      "Percentiles over averages: An `Average` latency of 45ms can hide 5% of checkout users waiting **8,000ms**! Always graph and alarm on CloudWatch Extended Statistics **`p95` and `p99` `TargetResponseTime`**.",
      "ALB S3 Access Logs + Athena: Enable S3 access logs to query per-request `request_processing_time`, `target_processing_time`, and `response_processing_time` in SQL via Amazon Athena to prove in 30 seconds whether slowness is in the LB, the backend app, or a slow mobile client reading the response!"
    ],
    stackExample: {
      title: "High-Signal CloudWatch Production Alarms Every AWS ALB Must Have",
      code: `# 5 Actionable ALB Production Alarms (Page on symptoms, not noise):
1. UnHealthyHostCount > 0                    (for >= 2 mins — degraded fleet redundancy)
2. HTTPCode_ELB_5XX_Count > 10/min           (LB <-> Target socket resets / timeouts / 502 / 504)
3. Target 5XX Error Rate > 1.0%              (HTTPCode_Target_5XX / RequestCount math expression)
4. TargetResponseTime p95 > 400ms            (for 3 of 5 mins — SLO tail-latency breach)
5. RejectedConnectionCount > 0               (ALB surge capacity saturated)`
    },
    pitfalls: "Never enable ALB S3 Access Logs for the first time *during* an outage—turn them on from Day 1 with an S3 Lifecycle rule (e.g., transition to Glacier/expire after 30–90 days) so forensic evidence is already waiting when a 3 AM incident strikes!",
    rubric: ["Distinguish HTTPCode_ELB_5XX (LB/network) vs HTTPCode_Target_5XX (app code)", "Use P95/P99 TargetResponseTime percentiles (not Average) + HealthyHostCount + ConsumedLCUs/RejectedConnectionCount", "Enable S3 ALB Access Logs (queryable with Athena) + X-Ray trace correlation"]
  },
  {
    id: 59,
    chapter: 6,
    q: "How would you handle unhealthy EC2 instances automatically?",
    concept: "Target group health checks and Auto Scaling",
    layer: "Deployment & Ops",
    stacks: ["AWS", "Node.js", "Python"],
    simPreset: "server-crash",
    tldr: "Change your Auto Scaling Group's `HealthCheckType` from the default `EC2` (hypervisor VM ping only) to **`ELB`**, with a calibrated **`HealthCheckGracePeriod`** (e.g., 120–180s). ALB immediately stops sending user traffic to an instance failing `/healthz`, and the ASG automatically terminates the broken instance, boots a clean replacement from the Launch Template, and registers it once healthy.",
    flow: "Node OOM/Deadlock ──▶ Fails ALB /healthz (10s) ──▶ 1. ALB stops traffic immediately ──▶ 2. ASG (HealthCheckType=ELB) terminates EC2 & launches fresh replacement!",
    howItWorks: [
      "The default AWS trap (`HealthCheckType = EC2`!): By default, an ASG ONLY checks if the EC2 hypervisor/hardware is running. If your Node.js/Python app crashes, runs out of disk, or deadlocks while Ubuntu stays booted, ALB stops routing traffic—**but the ASG thinks the VM is 100% fine and NEVER replaces it**!",
      "Enabling `HealthCheckType = ELB`: Links ALB Target Group health directly to ASG lifecycle replacement so hung application processes self-heal automatically at 3 AM without waking an engineer.",
      "Critical Grace Period safety: Set `HealthCheckGracePeriod = 150s` (exceeding worst-case boot + warm-up time). If set to `0s` or `15s`, the ASG kills brand-new instances while they are still booting in an endless termination loop!"
    ],
    stackExample: {
      title: "AWS CLI — Upgrade ASG to ELB Health-Check Self-Healing + Safe Grace Period",
      code: `aws autoscaling update-auto-scaling-group \\
  --auto-scaling-group-name prod-node-api-asg \\
  --health-check-type ELB \\
  --health-check-grace-period 150`
    },
    pitfalls: "Pair `HealthCheckType = ELB` strictly with a **local shallow `/healthz`** (Q16/Q18)! If `/healthz` fails whenever RDS MySQL blips for 20 seconds, `HealthCheckType = ELB` will instruct AWS Auto Scaling to **terminate and reboot your entire EC2 fleet simultaneously**!",
    rubric: ["Explain why default ASG HealthCheckType='EC2' misses app crashes/deadlocks -> switch to 'ELB'", "Two-speed action: ALB stops traffic fast (~10s), ASG terminates & launches replacement VM", "Set HealthCheckGracePeriod > boot time (prevent boot-kill loop) + keep /healthz independent of shared DB"]
  },
  {
    id: 60,
    chapter: 6,
    q: "How would you design a globally available application?",
    concept: "Route 53, CloudFront, Multi-Region",
    layer: "Edge & DNS",
    stacks: ["AWS", "React", "Node.js", "Python", "MySQL", "Redis"],
    simPreset: "geo-routing",
    tldr: "Combine an active **Global Edge Tier** (Route 53 + AWS Shield/WAF + CloudFront serving the React SPA from S3 and caching API reads across 600+ PoPs) with **Multi-Region Active-Active or Active-Warm-Standby VPCs** (`us-east-1`, `eu-central-1`, `ap-south-1`), each running Multi-AZ ALBs, autoscaled Node.js & Python fleets, local ElastiCache Redis, and **Amazon Aurora Global Database (MySQL-compatible)** providing local <5ms read replicas in every region plus <1s cross-region replication and <60s regional writer failover.",
    flow: "Global User ──▶ Route 53 + CloudFront + WAF (600+ Edge PoPs: React S3 + Cached GETs)\n            ──▶ Nearest Regional ALB (us-east-1 | eu-central-1 | ap-south-1)\n                └──▶ Multi-AZ Node.js & Python ASGs ──▶ Local Redis + Aurora Global MySQL (Local Reads <5ms, Write Forwarding / <60s Regional Failover)",
    howItWorks: [
      "1. Edge & Static Assets: Host versioned React assets (`app.8f3a1.js`) on S3 behind CloudFront Origin Access Control (OAC) with `Cache-Control: immutable, max-age=31536000`—99% of UI assets load in <20ms worldwide even if an entire compute region fails.",
      "2. Global Routing & Protection: AWS Shield + WAF at CloudFront; dynamic `/api/*` routes via Route 53 Latency/Geolocation DNS (with health-checked failover) or AWS Global Accelerator into regional Multi-AZ ALBs.",
      "3. Regional Compute Independence: Each region (`us-east-1`, `eu-central-1`, `ap-south-1`) has zero cross-region synchronous service dependencies—running its own Node API ASG, Python worker ASG + SQS queues, RDS Proxy, and Multi-AZ ElastiCache Redis.",
      "4. Global Data Strategy: Use **Aurora Global Database (MySQL)** (storage-level physical replication <1s lag to secondary regions so 90% read queries execute locally in-region; writes either forward cleanly via Aurora Write Forwarding or shard by user's home region for true multi-master local writes), complemented by DynamoDB Global Tables for global session/auth tokens and S3 Cross-Region Replication for blobs."
    ],
    stackExample: {
      title: "Reference Global Architecture Summary — 99.99% Availability Blueprint",
      code: `Layer          | AWS Services                              | Latency / Resilience Guarantee
---------------|-------------------------------------------|-----------------------------------------------
DNS & Edge     | Route 53 + CloudFront + WAF + Shield      | <20ms global static & cached GETs, edge DDoS block
Regional Entry | Multi-AZ ALB (3 AZs/region)               | Zero single-AZ SPOF, L7 microservice routing
Compute        | Node.js API ASG + Python Worker ASG + SQS | Elastic 50-55% target tracking + async buffer
Cache & Pool   | ElastiCache Redis Multi-AZ + RDS Proxy    | <1ms hot reads, protects MySQL max_connections
Global Data    | Aurora Global MySQL + S3 CRR              | <5ms local regional reads, RPO <1s, RTO <60s`
    },
    pitfalls: "Don't deploy new code or Terraform changes to **all global regions simultaneously**! Roll changes progressively with bake windows (`Region 1 Canary → Region 1 Full → 2h soak → Region 2 → Region 3`)—because the #1 killer of globally distributed systems is a global simultaneous bad deployment!",
    rubric: ["Edge tier: Route 53 + CloudFront + S3 React SPA + AWS WAF/Shield", "Regional tier: Multi-Region x Multi-AZ ALBs + independent Node/Python ASGs + Redis + RDS Proxy", "Data & Ops: Aurora Global MySQL (<1s cross-region lag, local reads, write forwarding/home-shard) + staggered regional deployments"]
  }
];

window.SD_QUESTIONS = (window.SD_QUESTIONS_PART1 || []).concat(window.SD_QUESTIONS_PART2 || []);
