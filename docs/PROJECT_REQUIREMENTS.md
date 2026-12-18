# DemoLens — Project Requirements

> **Product:** DemoLens  
> **Tagline:** Analyze. Relive. Improve.  
> **Short description:** CS2 demo analysis, automatic highlights, replay and AI-powered coaching platform.  
> **Document status:** Consolidated requirements baseline  
> **Version:** 1.1<br>
> **Primary launch market:** Uzbekistan  
> **Product direction:** Full platform vision, delivered through phased development  
> **Last consolidated:** 18 December 2026
>
> **Release scope** includes [35 product acceptance requirements in Uzbek](PRODUCT_ACCEPTANCE_UZ.md) and [Settings and delivery sequence](SETTINGS_AUDIT_UZ.md) under §20.

---

## 1. Executive Summary

DemoLens is a multi-surface platform for competitive Counter-Strike 2 players, teams, coaches and content creators. It connects match sources where permitted, obtains and processes demo files, extracts match events and statistics, identifies notable moments, and provides analytics, replay experiences, video exports and evidence-grounded AI coaching.

The product consists of:

- Web platform.
- Cross-platform desktop agent for Windows, Linux and macOS.
- Full-featured iOS and Android companion/mobile platform.
- Backend and processing infrastructure.
- Public developer platform and SDKs.
- Community, team and tournament features.

The long-term product ambition is a **Full Platform Launch**. This is not an instruction to build every feature in the first sprint. Delivery must follow a phased roadmap, with technical proof-of-concepts and measurable release gates for high-risk capabilities.

### 1.1 Non-negotiable product principles

1. Never collect Steam passwords or session cookies.
2. Steam OpenID authentication must not be confused with Game Coordinator (GC) authorization or demo retrieval.
3. Never claim a demo can be retrieved automatically until the method is technically validated and permitted by the relevant platform.
4. A demo parser extracts structured events; it does not itself produce an MP4 or a faithful 3D game replay.
5. AI conclusions must be grounded in structured evidence. The AI must not invent statistics or claim certainty where evidence is insufficient.
6. Public profiles, leaderboards and competitive claims must distinguish verified from unverified data.
7. User privacy is private-by-default, with granular controls.
8. Architecture may be prepared for scale, but expensive infrastructure must be activated only when usage justifies it.
9. Full Launch is the destination; phased development is the execution strategy.
10. The initial project is budget-constrained. Open-source tools, local processing and a proof-first approach are preferred where practical.

---

## 2. Product Goals and Non-Goals

### 2.1 Goals

- Automatically detect eligible competitive matches and retrieve available demos through supported, permitted methods.
- Support manual demo import as a fallback and for testing.
- Parse match data and compute reliable statistics.
- Detect configurable highlight events.
- Provide 2D tactical replay first, then 3D replay capabilities.
- Render shareable highlight videos in common social formats.
- Provide player, match, map, round and team analytics.
- Offer an AI Coach that explains findings using traceable match evidence.
- Support team collaboration, tournaments, leaderboards and community features.
- Provide developer APIs, SDKs and webhooks.
- Maintain a privacy-first and security-focused product.

### 2.2 Non-goals / explicit boundaries

- DemoLens is not an anti-cheat client and must not interfere with CS2 or bypass anti-cheat protections.
- DemoLens must not use credential theft, session-cookie extraction, undocumented bypasses or prohibited automation to obtain demos.
- A browser-based 3D map viewer is not automatically equivalent to an in-game POV replay.
- No guarantee is made that every Steam or FACEIT match will have an accessible demo.
- No guarantee is made that all analytics metrics are available or perfectly reconstructable from every demo.
- No guarantee is made that all rendering resolutions and formats are included in every pricing tier.
- Multi-provider AI support does not mean every provider receives every user's data.

---

## 3. Target Users and Market

### 3.1 Initial market

- Launch market: Uzbekistan.
- Product architecture and localization: designed for international expansion.
- Initial acquisition focus: Uzbek CS2 communities, Telegram/Discord groups, Steam communities, creators and local tournaments.
- Later expansion: Central Asia, then broader international markets.

### 3.2 User personas

- Competitive player: reviews their matches, performance and mistakes.
- Team player: shares match insights and highlights with teammates.
- Coach: reviews players, rounds, strategies and team performance.
- Team owner/manager: manages roster, team analytics and tournament participation.
- Content creator: creates highlight videos for TikTok, Reels and YouTube.
- Developer/partner: builds integrations and tools using DemoLens APIs.

### 3.3 Account and team roles

Global account roles:
- User
- Pro
- Admin

Team-scoped membership roles:
- Team Owner
- Team Member
- Coach

Team roles are memberships, not global account roles. A user may be a coach in one team and a member in another.

---

## 4. Product Surfaces

### 4.1 Web Platform

- Next.js + TypeScript.
- Responsive browser experience.
- Dashboard, match history, player profile, analytics, highlights, replay, AI Coach, teams, tournaments, community and settings.
- REST API for standard requests.
- WebSocket for real-time progress and notifications.
- 3D replay components loaded lazily to avoid slowing ordinary dashboard screens.

### 4.2 Desktop Agent

Supported operating systems:
- Windows
- Linux
- macOS

Operation:
- Background auto-start (user-controlled).
- Manual start/stop mode.
- Offline task queue.
- Reconnect and synchronization.
- Agent health and version reporting.
- CPU/RAM/GPU monitoring.
- Local demo discovery and parsing where technically and legally supported.
- Clear permission and privacy controls.

Technology direction:
- Tauri shell.
- Rust core for OS/process integration, task lifecycle and resource management.
- React UI.
- Python worker for demo parsing (candidate: `demoparser2`, subject to validation).
- Explicit process boundary between Rust orchestration and Python parsing; avoid duplicated responsibilities.

Agent authentication:
- OAuth 2.0 Device Authorization Flow.
- Unique device identity / Device ID.
- Short-lived access tokens.
- Refresh-token rotation and revocation.
- Multiple devices per account.
- Secure OS credential storage: Windows Credential Manager, macOS Keychain, Linux Secret Service where available.
- TLS for network communication.
- mTLS is an additional service/device-channel hardening option, not a replacement for OAuth. Client certificate lifecycle and platform support must be validated before making it mandatory.
- Audit trail and device version/status monitoring.

Cross-platform caveat: cross-platform Tauri UI does not prove that Steam/GC interactions work equally on Windows, Linux and macOS. Each OS requires a separate feasibility test.

### 4.3 Mobile Application

- Full mobile platform ambition for iOS and Android.
- Technology direction: React Native + TypeScript.
- Match history, profiles, analytics, highlight playback, sharing, AI Coach, teams, tournaments, community, leaderboard, notifications and account settings.
- REST + WebSocket communication.
- Mobile does not replace the Desktop Agent's local Steam/demo responsibilities.
- Release after core backend and product contracts stabilize.

### 4.4 Admin Platform

- Dedicated role-protected administration experience.
- User/account management.
- Match/demo processing monitoring.
- Anti-cheat review dashboard.
- Reports, moderation, bans and appeals.
- Fraud/risk review.
- Queue and worker management.
- Storage monitoring.
- Feature flags and configuration.
- Support ticket management.
- Audit logs.
- Admin permissions must be granular; no assumption that every admin has unrestricted access.

---

## 5. Functional Requirements

### 5.1 Authentication and identity

Supported sign-in methods:
- Steam OpenID.
- Email + password.
- Google OAuth.
- Discord OAuth.

Additional requirements:
- Email verification.
- Password reset.
- Optional 2FA.
- Active session management.
- Suspicious-login detection.
- API token management.
- Desktop Agent device authorization.
- Account linking requires proof/reauthentication of each identity.
- Steam OpenID is identity authentication only; it does not grant GC access or demo retrieval rights.

### 5.2 Match detection and demo acquisition

Primary desired workflow:
1. Detect a newly completed eligible match.
2. Check demo availability using an approved integration path.
3. Download the demo when access is available and permitted.
4. Verify source/provenance and calculate file hash.
5. Deduplicate and create an idempotent processing task.
6. Parse locally or in an approved worker.
7. Send structured results to the backend.
8. Queue AI analysis and optional rendering.
9. Notify the user as tasks complete.

Requirements:
- Automatic synchronization is the preferred mode.
- Retry with backoff and idempotency.
- Offline agent queue and later synchronization.
- Manual demo upload/import remains available.
- Clear user-visible states: waiting, unavailable, downloaded, parsing, analyzed, rendering, ready, failed, needs attention.
- Demo retention windows and platform limitations must be communicated.
- Never promise universal automatic demo access.
- Share-code/GC workflows, rate limits, availability, retention and platform terms must be validated by PoC.
- FACEIT match metadata availability does not imply FACEIT demo download availability.

### 5.3 Match modes and integrations

Initial competitive focus:
- CS2 Premier.
- CS2 Competitive.
- FACEIT competitive matches, subject to supported metadata/demo access.

Excluded from initial competitive scope:
- Deathmatch.
- Wingman.
- Practice.
- Community servers.

Integration strategy:
- Steam as primary match identity/integration source.
- FACEIT for supported match history/results and demo access only where permitted.
- Adapter architecture for additional CS2 platforms later.
- “Multi-CS” means multiple CS2 platform integrations, not multiple different games.

### 5.4 Demo parsing and analytics

Parser responsibilities:
- Parse demo format.
- Extract rounds, players, teams, kills, deaths, assists and supported events.
- Extract positions, movement and utility events where available.
- Produce normalized event data and parser metadata.
- Store parser version and source provenance.
- Support regression tests for every parser update.

Candidate parser:
- `demoparser2` (must be benchmarked and validated before adoption).

Analytics:
- Kills, deaths, assists, K/D.
- ADR.
- Headshot percentage.
- KAST.
- Rating (formula and version must be explicit).
- Entry duels / entry success.
- Clutch attempts and success.
- Utility damage and utility usage.
- Opening duels.
- Match/map/round/player profiles and progress.
- Map heatmaps.
- Positioning and movement analysis.
- Economy and round-by-round analysis.

Accuracy rules:
- Every metric must have a documented formula, source fields and limitations.
- Metrics that cannot be reliably computed must be marked unavailable, not estimated silently.
- Different rating formulas must not be mixed without labeling.
- Benchmark against a human-reviewed demo dataset.

### 5.5 Highlight detection

Initial event categories:
- ACE.
- 3K / 4K.
- Clutch 1vX.
- Wallbang.
- No Scope.
- Entry Frag.
- Multi Kill.
- Round Winner.

Capabilities:
- Automatic detection.
- User-selected custom moments.
- Timeline/event markers.
- Configurable thresholds and event rules.
- Highlight confidence / evidence references.
- User correction feedback.
- Precision and recall measurement on a labeled benchmark set.

### 5.6 Replay Engine

Two layers:

**2D tactical replay (first):**
- Tactical radar/map.
- Player positions and movement.
- Kills and event markers.
- Smoke, flash, molotov and HE trajectories where reconstructable.
- Round navigation and playback timeline.

**3D replay (later):**
- 3D map.
- Player POV where reconstructable.
- Free camera.
- Playback speed.
- Round navigation.
- Timeline and event markers.

Technology direction:
- Three.js / React Three Fiber / WebGL.
- Map assets must be licensed, permitted or self-created.
- Demo data may not contain all animation, sound or visual state required for a faithful reproduction.
- Browser reconstruction must be clearly distinguished from native in-game replay.

### 5.7 Video rendering and export

Output:
- MP4.
- 720p, 1080p and 4K.
- 16:9, 9:16 and 1:1.
- Presets for TikTok, Instagram Reels and YouTube.

Visual styles:
- Clean gameplay.
- Esports cinematic overlays.
- Kill counter, nickname and rank overlays.
- Animated transitions.
- Custom templates, logos, colors, intro/outro.
- User-created and saved templates.

Important separation:
- Demo parser extracts data.
- Replay engine reconstructs a visual scene.
- Rendering/capture engine produces MP4.
These are separate systems with separate tests and resource budgets.

Tiering:
- All formats are product capabilities, not a promise that all are free.
- Free/Pro/Team availability, resolution caps and credit costs are a future pricing decision.
- Rendering queue and GPU capacity must be cost-aware.

### 5.8 AI Coach

Full AI ecosystem:
- Personal coach.
- Round analysis.
- Positioning and utility analysis.
- Aim/duel analysis only where demo evidence supports it.
- Training plans.
- Team analysis.
- Opponent scouting where data is legitimately available.
- Interactive AI chat.
- Match comparisons and progress summaries.

AI architecture:
- AI Gateway.
- Multi-provider capability: OpenAI, Gemini, Anthropic and local LLMs.
- Model routing and fallback.
- Cost tracking per user/request.
- Language and context-aware routing.
- Local LLM fallback where feasible.
- Rule-based/statistical layer computes facts first.
- LLM explains structured evidence; raw `.dem` files are not sent directly to an LLM.

Explainability:
- Every claim references match/round/timestamp/event/statistic when possible.
- Confidence score must be calibrated using evaluation data, not invented by the model.
- Uncertainty warnings.
- Alternative strategies.
- Comparison with prior matches.
- User feedback.
- If evidence is insufficient, the system must say so and avoid a conclusion.

AI data training policy:
- Explicit opt-in only.
- Consent must be separate, optional and revocable.
- Using AI features does not imply training consent.
- Non-opt-in data must not enter training pipelines.
- Track dataset provenance and consent state.
- Provider data handling must be reviewed independently.

AI benchmarking:
- Curated benchmark dataset.
- Expert review.
- Hallucination and evidence-grounding checks.
- Multilingual evaluation.
- Model comparison.
- Latency and token-cost benchmarks.
- Regression tests.
- Model version tracking.
- User feedback analysis.

### 5.9 Teams, tournaments and community

Full community vision:
- Team creation and roster.
- Team Owner / Member / Coach roles.
- Coach dashboard.
- Team analytics.
- Tournaments and brackets.
- Global leaderboard.
- Public player profiles.
- Friends and follow.
- Shareable highlights.

Rollout rules:
- Build in phases.
- Leaderboards rely on verifiable match data.
- Display verification status.
- Suspicious results go to review; automated risk score alone must not automatically punish a user.
- Privacy settings apply to profile, match, highlight and stats independently.

### 5.10 Notifications

Channels:
- Web Push.
- Desktop notifications.
- Email.
- Telegram Bot.

Events:
- Match detected.
- Demo downloaded.
- Analysis completed.
- ACE/clutch found.
- Video ready.
- Team invitation.
- Tournament update.
- AI report ready.

Requirements:
- User controls event types and channels.
- Rate limits and digest controls to prevent spam.
- Delivery status and retry policy.
- Sensitive content should not be exposed in lock-screen notifications by default.

### 5.11 Support and feedback

Full support ecosystem:
- FAQ and knowledge base.
- AI Support Assistant.
- Ticket management.
- Priority and status tracking.
- Email notifications.
- Community forum.
- Feature requests and voting.
- Bug reports and attachments.
- Feedback collection and support analytics.
- AI assistant escalates unresolved issues to human support/moderation.

### 5.12 Public Developer Platform

Selected direction: Developer Platform.
- Versioned Public REST API (`/api/v1/`).
- OAuth 2.0 and scoped API keys.
- Webhooks.
- Python and JavaScript SDKs.
- Developer portal and API documentation.
- Rate limiting and usage analytics.
- App registration and permissions.
- API versioning and deprecation policy.

GraphQL is not required initially. Add only if a demonstrated use case justifies it.

---

## 6. UX, Brand and Localization

### 6.1 Brand identity

- Name: **DemoLens**
- Tagline: **Analyze. Relive. Improve.**
- Product descriptor: **CS2 Demo Analysis, Highlights & AI Coaching**
- Brand personality: competitive, precise, intelligent, modern, trustworthy.
- Logo concept: stylized “D” combined with a play/analysis lens motif.
- Primary visual direction: Esports Gaming + Hybrid Gaming/SaaS + custom design system.
- Dark-first interface.
- Neon purple and electric blue accents.
- Strong readability and low visual clutter.
- Animation must not compromise dashboard performance.

### 6.2 Brand colors

| Token | Hex | Usage |
|---|---|---|
| Primary Violet | `#855CFF` | Primary brand/action |
| Deep Purple | `#6D28D9` | Secondary brand |
| Electric Cyan | `#22D3EE` | Secondary accent |
| Success Green | `#10B981` | Success states |
| Warning Amber | `#F59E0B` | Warnings |
| Error Red | `#EF4444` | Errors |
| Dark Navy | `#0B0F1A` | Main background |
| Surface | `#151B2B` | Cards/panels |
| Elevated Surface | `#1E2638` | Elevated panels |
| Text Primary | `#F9FAFB` | Main text |
| Text Secondary | `#A1A1AA` | Supporting text |
| Border | `#2B3448` | Dividers/borders |

Light theme may be supported, but dark is the default brand experience.

### 6.3 Typography

- UI/body: Inter.
- Code/technical values: JetBrains Mono.
- Use consistent type scale and accessible line height.
- Font files and licenses must be included/verified before redistribution.

### 6.4 Design system

- Design tokens for colors, spacing, typography, radii, shadows and motion.
- Reusable component library.
- Web, desktop and mobile share visual language while respecting platform conventions.
- Charts must have text/table alternatives.
- Use Framer Motion / GSAP selectively; respect reduced-motion preference.
- Three.js content must be lazy-loaded and gracefully degrade on unsupported devices.

### 6.5 Accessibility

Selected: Advanced Accessibility.
- WCAG 2.2 AA as baseline.
- Keyboard navigation.
- Screen reader support.
- Reduced Motion.
- Captions/subtitles where applicable.
- Customizable text scaling.
- Dyslexia-friendly font option.
- Contrast controls.
- Accessible charts and data tables.
- Visible focus states and accessible forms.

### 6.6 Localization and region

Languages selected:
- English (default).
- Uzbek.
- Russian.
- Turkish.
- Spanish.
- Portuguese.
- German.
- French.

Auto-detection + manual override:
- Detect browser/OS language and timezone.
- User may override language, timezone, region and formatting.
- Manual settings take precedence.
- Localize dates, numbers, currency and time.
- Do not infer currency solely from IP.
- Keep UI, desktop, mobile, email, notifications, AI Coach and video-template text localizable.

---

## 7. Monetization and Usage Limits

### 7.1 Business model

Selected: Freemium + Ads.
- Basic demo analysis remains free within fair-use limits.
- Ads may be shown to free users.
- Pro is intended to provide ad-free experience and premium analytics/rendering capabilities.
- Team features may use a separate Team tier.
- Ads must not interrupt processing or compromise usability.
- Ad provider policies and applicable law must be followed.

### 7.2 Billing

Selected: Later.
- No payment integration required for initial MVP.
- Prepare entitlement/subscription boundaries so billing can be added later.
- Future providers: Stripe, Click, Payme and other regional/international providers, subject to availability and business eligibility.
- Future billing features: monthly/yearly subscriptions, free trial, promo codes, referral discounts, auto-renewal, cancellation, refund management, invoices and payment history.
- Do not imply these integrations are already approved or available.

### 7.3 Adaptive usage limits

Selected: Adaptive hybrid quotas.
- Daily/monthly quotas.
- Credit-based operations where useful.
- Dynamic throttling.
- Separate quotas for demo sync, parsing, AI, rendering, storage and API.
- Show estimated credit/resource cost before expensive actions.
- Transparent usage history.
- Fair-use policy.
- Queue priority by tier without starving free users.

### 7.4 Storage quotas and retention

Selected: Adaptive storage quota.
- Track GB, file count, file type and retention.
- Separate quota for raw demos, replay data and MP4 exports.
- Warn before reaching quota.
- Do not silently delete user content when quota is exceeded.

Selected retention: Hybrid.
- Raw demos are temporary and subject to configured retention.
- Pro may receive longer retention in future pricing.
- Metadata, events and analytics may be retained longer under privacy policy.
- User-selected highlights and exports have separate retention.
- Lifecycle cleanup and storage quotas.
- Account deletion must cover object storage, cache, derived data and backups according to documented deletion schedules.
- Exact retention periods and tier limits remain to be decided from storage cost and legal review.

### 7.5 Processing queues

Selected: Hybrid scheduling.
- Separate queues for parsing, AI and rendering.
- Priority by Team/Pro/Free entitlement.
- FIFO within a priority class.
- Adaptive scheduling by task complexity and resource availability.
- Queue aging/fairness so free tasks do not wait indefinitely.
- Retry, timeout, idempotency and Dead Letter Queue.
- Queue progress visible to users.

---

## 8. Verification, Anti-Cheat and Integrity

### 8.1 Full anti-cheat/data-integrity controls

- Rate limiting and input validation.
- Demo hash verification.
- Parser version tracking.
- Match identity checks.
- Duplicate detection.
- Suspicious statistics detection.
- Replay validation.
- Leaderboard anti-manipulation.
- Audit trail.
- Risk scoring.
- Manual review.

Hash proves file integrity after hashing; it does not prove that the demo originated from a genuine match. Provenance and source verification are separate requirements.

### 8.2 Tiered match verification

Each match has one of:
- **Verified:** source and match identity have sufficient verifiable evidence.
- **Partially Verified:** some checks pass but provenance/evidence is incomplete.
- **Unverified:** source or match identity cannot be confirmed.

Rules:
- Verification status is visible where relevant.
- Leaderboard eligibility requires an explicit policy and sufficient verification.
- Do not treat every unverified match as fraudulent.
- Risk score is a review signal, not automatic proof of wrongdoing.
- Moderation decisions require audit trail and appeal/review path.

---

## 9. Technical Architecture

### 9.1 Architecture style

Selected: Hybrid Services.
- Modular Django REST Framework core.
- FastAPI AI service.
- Celery workers.
- Dedicated parser and rendering workers.
- Redis for queues/cache.
- WebSocket for progress and real-time events.
- gRPC for selected internal service communication only where justified.
- Webhooks for external event delivery.

Avoid premature microservice sprawl. Start as a modular system and extract independently scalable services only when load, ownership or deployment needs justify it.

### 9.2 Backend stack

- Django + Django REST Framework: primary API, identity, user accounts, permissions, billing/entitlements, teams and core business logic.
- FastAPI: AI Gateway and AI orchestration service.
- Celery: asynchronous jobs.
- Redis: queue/cache.
- PostgreSQL: initial source of truth.
- WebSocket: progress and notifications.
- gRPC: internal service calls where beneficial.
- Webhooks: partner/external event integration.

### 9.3 Frontend stack

- Next.js + TypeScript.
- Tailwind CSS.
- Framer Motion.
- GSAP selectively.
- Three.js / React Three Fiber / WebGL for replay.
- TanStack Query.
- Zustand.
- WebSocket client.
- React Native + TypeScript for mobile.

### 9.4 Data stack

Long-term selected stack:
- PostgreSQL for transactional core.
- TimescaleDB for time-series/performance data where justified.
- ClickHouse for high-volume event analytics where justified.

Implementation rule:
- Start with PostgreSQL.
- Do not deploy PostgreSQL + TimescaleDB + ClickHouse simultaneously just because they are in the target architecture.
- Activate TimescaleDB/ClickHouse only after measured query/load requirements justify the operational cost.
- Define data ownership and synchronization contracts before introducing additional stores.

### 9.5 Object storage

- S3-compatible object storage target (e.g. Cloudflare R2 or another provider, subject to pricing/availability).
- MinIO for local development.
- Store demos, MP4 exports, replay data, avatars and team logos.
- Lifecycle rules, versioning where appropriate, encryption and access controls.
- Signed URLs for private downloads.
- Retention and deletion policy must include replicas and backups.

### 9.6 API communication

Hybrid:
- REST `/api/v1/`.
- WebSocket for real-time updates.
- gRPC for selected internal communication.
- Webhooks for external systems.

Real-time events:
- Demo download.
- Parsing progress.
- Highlight detection.
- Rendering progress.
- Agent status.
- Team and tournament notifications.
- AI report readiness.

### 9.7 Deployment

Selected: Hybrid Deployment.
- MVP/local and early staging: Docker Compose.
- CI/CD: GitHub Actions.
- Automated tests, lint, type-check and image builds.
- Staging and production environments.
- Migration validation.
- Rollback strategy.
- Desktop Agent release automation.
- Kubernetes/managed cloud only when scale and operational capacity justify it.

### 9.8 Scaling

Selected: Hybrid Auto-Scaling.
- Vertical and horizontal scaling.
- Queue-based worker scaling.
- Separate API, parser, AI and rendering pools.
- GPU worker pool for rendering.
- Resource-aware scheduling.
- Load balancing.
- CPU/RAM/GPU monitoring.
- Capacity planning and graceful degradation.
- Multi-region deployment deferred until user geography and latency justify it.

---

## 10. Security, Privacy and Legal

### 10.1 Security

Selected: Enterprise Security Architecture.
- TLS/HTTPS.
- Encryption at rest.
- Secure password hashing.
- OAuth 2.0, token rotation and RBAC.
- WAF where appropriate.
- Secrets management.
- Zero-trust principles.
- SAST/DAST.
- Dependency and vulnerability scanning.
- Threat modeling.
- Penetration testing.
- Audit logs.
- Incident response.
- Vulnerability disclosure and bug bounty policy.

SOC 2 / ISO 27001 readiness is not certification. Formal certification requires a separate scope, audit and budget.

### 10.2 Privacy

Selected: Privacy-First.
- Private-by-default profiles.
- Granular consent for profile, match, highlight and stats.
- Steam ID public display only with consent.
- Data minimization.
- AI data controls.
- Data export and account deletion.
- Encryption.
- Processing transparency.
- Retention controls.
- Backup/cache/derived-data deletion lifecycle.
- Regional privacy laws reviewed for each target market.

### 10.3 Legal and platform compliance

Selected: Full Legal Compliance.
- Terms of Service.
- Privacy Policy.
- User Agreement.
- Steam/Valve and FACEIT platform terms.
- API usage policies.
- Trademark and asset licensing.
- GDPR and applicable local legislation.
- Data Processing Agreements where needed.
- Copyright takedown workflow.
- Security incident notification.
- Legal risk register and periodic review.

Critical rule: technical feasibility does not imply permission. Steam/GC methods, FACEIT demo access, game assets, maps, models, audio and redistribution of user-created videos require technical and legal validation. No bypass or prohibited access method may be used.

---

## 11. Observability, Reliability and Disaster Recovery

### 11.1 Observability

Selected: Full Observability.
- Prometheus.
- Grafana.
- Loki.
- Sentry.
- OpenTelemetry.

Monitor:
- API latency/errors.
- Agent online/offline.
- Parser failure rate.
- Queue backlog and stuck jobs.
- Rendering duration/failures.
- AI token usage and cost.
- Database performance.
- Storage usage.
- CPU/RAM/GPU.
- Integration health.
- Alerts for critical errors, queue stalls and prolonged agent offline.

### 11.2 Backup and Disaster Recovery

Selected: Enterprise DR architecture.
- Automated PostgreSQL backups.
- WAL archiving.
- Point-in-Time Recovery.
- Object storage versioning where supported.
- Encrypted off-site backups.
- Backup integrity checks.
- Automated restore tests.
- Disaster Recovery Plan.
- Failover/recovery tests.
- RPO/RTO objectives to be set per data class and budget.
- Backup success is not accepted without successful restore testing.

### 11.3 Third-party integration resilience

Selected: Resilient Integration Platform.
- Provider adapters.
- API version management.
- Circuit breakers.
- Retry with exponential backoff.
- Fallback providers only where a real alternative exists.
- Health checks.
- Webhook signature verification.
- Dependency monitoring.
- Provider failure alerts.
- Graceful degradation.

Do not claim a fallback for a unique source such as Steam demo retrieval if no legitimate alternative exists.

---

## 12. Release, Versioning and Development Workflow

### 12.1 Release management

Selected: Enterprise Release Management.
- Semantic Versioning.
- Automated CI/CD.
- Desktop Agent auto-update.
- Stable/Beta/Nightly channels.
- Staged rollout and canary releases.
- Feature flags.
- Compatibility matrix.
- Parser version compatibility.
- Emergency rollback.
- Release notes and deployment audit.
- Local task queue and user files must survive failed agent updates.

### 12.2 Git workflow

Selected: Trunk-Based Development.
- `main` remains releasable.
- Short-lived feature branches.
- Pull Requests.
- Mandatory code review.
- Automated CI checks.
- Feature flags for incomplete work.
- Protected branches.
- Semantic commit conventions.
- Frequent integration.
- Release branches only when needed.

### 12.3 Database migration

Selected: Expand-and-Contract / Zero-Downtime Migration.
- Backward-compatible schema changes.
- Expand-and-contract pattern.
- Staged migrations.
- Automated migration validation.
- CI migration tests.
- Backup verification before critical changes.
- Rollback and forward-fix strategy.
- Production migration monitoring.
- Cross-database schema governance only when additional stores are activated.

Database rollback is not always safe after data transformation. Forward-fix and restore procedures must be documented.

---

## 13. Testing and Quality Assurance

Selected: Complete QA System.
- Unit tests.
- Integration tests.
- E2E tests.
- Desktop cross-platform tests.
- Parser accuracy tests.
- Highlight detection precision/recall.
- Performance and load tests.
- Security tests.
- Visual regression.
- Chaos/failure testing.
- Real demo benchmark dataset.
- Mandatory regression tests for every parser update.

### 13.1 Strict Definition of Done

A feature is not done until:
- Acceptance criteria are met.
- Unit/integration/E2E tests pass as applicable.
- Code review is complete.
- Security checks pass.
- Performance benchmarks pass.
- Accessibility is checked.
- Monitoring and error handling exist.
- Documentation is updated.
- Staging verification is complete.
- Rollback/recovery path is understood.
- Module-specific evidence and limitations are documented.

### 13.2 Production Launch Gate

Selected: Strict.
- All critical tests pass.
- Security audit and penetration testing completed for release scope.
- Load/performance testing completed.
- Backup restore test passed.
- Monitoring and alerts active.
- Incident response plan ready.
- Rollback tested.
- No unresolved blocker/critical defects.
- Launch KPI thresholds must be set from benchmark results, not invented in advance.

A staged rollout remains a sensible operational technique even though the selected gate is Strict.

---

## 14. Roadmap

Selected: Phased Development, with Full Platform Launch as the final destination.

### Phase 0 — Feasibility and Proof of Concept
- Validate permitted Steam authentication and match discovery.
- Validate GC/demo retrieval path and limitations.
- Validate FACEIT metadata/demo access separately.
- Test demo retention and availability windows.
- Benchmark parser on real, legally obtained demos.
- Validate cross-platform Desktop Agent assumptions.
- Test a minimal replay/video pipeline.
- Produce a risk report and go/no-go decision.

**Exit criteria:** a permitted, repeatable path exists for at least one target match source, and the parser can extract a defined baseline of events with measured accuracy.

### Phase 1 — Core Platform
- Account/authentication.
- PostgreSQL schema.
- Core DRF API.
- Manual demo upload/import.
- Parser worker.
- Match and event data.
- Basic player/match analytics.
- Admin basics.
- CI/CD and observability foundation.

### Phase 2 — Automatic Sync and Highlights
- Desktop Agent first supported OS.
- Device authorization.
- Eligible match detection.
- Supported demo retrieval.
- Automatic parsing.
- Highlight detection.
- User notifications.
- Verification statuses and anti-cheat checks.

### Phase 3 — Web Platform and Team Features
- Full dashboard.
- Player profiles.
- Match history.
- Analytics.
- Highlight library.
- Team and coach workflows.
- Public profiles with privacy controls.
- Community foundations.

### Phase 4 — Replay and Video
- 2D tactical replay.
- 3D replay proof and progressive implementation.
- Rendering workers.
- MP4 exports and aspect-ratio presets.
- Custom templates.
- GPU queue/cost controls.

### Phase 5 — AI Coach
- AI Gateway.
- Evidence-grounded reports.
- Explainability and confidence calibration.
- Multi-provider routing.
- Benchmark and regression suite.
- AI chat and training plans.

### Phase 6 — Mobile, Community and Developer Ecosystem
- iOS/Android full platform.
- Tournaments and brackets.
- Leaderboard.
- Developer portal, SDKs and webhooks.
- More CS2 platform adapters.

### Phase 7 — Monetization and Expansion
- Ads implementation.
- Subscription/billing integrations when legally and commercially ready.
- Pro/Team entitlements.
- Storage and usage quotas.
- Regional expansion.
- Advanced scaling and optional additional databases.

Phases may overlap where dependencies are independent, but high-risk integrations must not be assumed complete.

---

## 15. KPIs and Success Metrics

Selected: Full KPI System.

### Growth
- Registrations.
- DAU / MAU.
- Referral conversion.
- Acquisition source.
- Activated users.

### Product
- Demo processing success rate.
- Time-to-result.
- Parser coverage and accuracy.
- Highlight precision and recall.
- D1/D7/D30 retention.
- Feature adoption.
- Failed job rate.

### Business
- Free-to-Pro conversion (when billing launches).
- Revenue.
- CAC.
- LTV.
- Churn.
- Ad engagement and revenue (subject to policy).

### Infrastructure
- API latency and error rate.
- Uptime.
- Queue backlog.
- Parser/rendering duration.
- Storage cost per active user.
- GPU utilization.
- Recovery time.

### AI
- Evidence-grounding score.
- Hallucination rate.
- Expert rating.
- Multilingual quality.
- Cost per request/user.
- Latency.
- Model fallback rate.

### Satisfaction
- NPS.
- Support resolution time.
- Bug reports.
- User feedback.
- Feature request adoption.

---

## 16. Open Decisions and Validation Register

The following are deliberately **not treated as proven facts**:

1. Exact Steam/GC demo retrieval method and its permitted use.
2. Exact FACEIT demo availability and API permissions.
3. Exact rate limits and demo retention windows for each source.
4. Cross-platform GC/demo interaction parity.
5. Parser coverage and metric accuracy by game/demo version.
6. Feasibility and fidelity of 3D replay reconstruction.
7. Rendering engine/capture approach and GPU cost.
8. Exact retention periods and Free/Pro/Team storage quotas.
9. Exact credit pricing and queue service objectives.
10. Exact Pro/Team prices and ad provider.
11. Exact RPO/RTO targets.
12. Exact AI providers, model costs and data processing terms.
13. Final legal review for Valve, FACEIT, CS2 assets and target jurisdictions.
14. Final launch KPI thresholds, to be set from benchmark results.
15. Final decision on mandatory client-side mTLS; OAuth device authorization remains the baseline.

### 16.1 Architecture approval status

The final “Full Architecture Governance” choice was presented but not explicitly selected before the requirements process was stopped. This document therefore records risk-gated technical validation as a required project practice, without falsely recording a final governance-option approval.

---

## 17. Key Risks and Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Steam/GC demo retrieval unavailable or disallowed | Critical | Phase 0 PoC; manual import fallback; no bypass |
| FACEIT demo access restricted | High | Separate API/terms validation; metadata-only fallback |
| Demo retention expires before sync | High | Fast detection, retries, local queue, user status |
| Parser inaccuracies | High | Benchmark dataset, formula documentation, regression suite |
| 3D replay scope underestimated | High | 2D first; separate renderer PoC; licensed assets |
| MP4 rendering cost | High | Queue quotas, GPU worker pool, credits and fair use |
| AI hallucinations | High | Evidence grounding, calibrated confidence, benchmark |
| Cross-platform agent complexity | High | OS-by-OS feasibility and release matrix |
| Over-engineered infrastructure | High | PostgreSQL first, Docker Compose first, scale on evidence |
| Storage cost growth | High | Lifecycle rules, adaptive quotas, retention |
| Leaderboard manipulation | High | Provenance, tiered verification, manual review |
| Privacy/deletion gaps | High | Data inventory, deletion lifecycle, backup policy |
| Full scope exceeds zero budget | Critical | Open-source tools, phased delivery, validate demand, defer paid services |

---

## 18. Repository Structure (Proposed)

```text
demolens/
├── apps/
│   ├── web/                 # Next.js web platform
│   ├── mobile/              # React Native app
│   ├── desktop/             # Tauri + React shell
│   └── admin/               # Admin interface (may share web app)
├── services/
│   ├── core-api/            # Django REST Framework
│   ├── ai-gateway/          # FastAPI AI orchestration
│   ├── parser-worker/       # Python demo parsing
│   ├── analytics-worker/    # Metric computation
│   └── render-worker/       # Replay/video rendering
├── packages/
│   ├── api-sdk-python/
│   ├── api-sdk-js/
│   ├── shared-contracts/
│   └── design-system/
├── agent/
│   ├── rust-core/
│   └── python-worker/
├── infra/
│   ├── docker/
│   ├── monitoring/
│   ├── deployment/
│   └── backup/
├── docs/
│   ├── PROJECT_REQUIREMENTS.md
│   ├── ARCHITECTURE.md
│   ├── API_SPECIFICATION.md
│   ├── DATABASE_SCHEMA.md
│   ├── SECURITY.md
│   ├── QA_TEST_PLAN.md
│   ├── DEPLOYMENT.md
│   ├── RISK_REGISTER.md
│   └── ROADMAP.md
└── README.md
```

This is a proposed structure, not a requirement to create every service as a separate deployable unit from day one.

---

## 19. Final Product Definition

**DemoLens is a CS2 competitive analysis platform that turns match demos into measurable performance insights, shareable highlights, replay experiences and evidence-grounded AI coaching.**

The product is designed for a full ecosystem across web, desktop and mobile, with community and developer capabilities. It must be built through phased, evidence-driven development. The first technical priority is not the 3D interface or the AI chatbot: it is proving a reliable, permitted demo acquisition and parsing pipeline.

**The first go/no-go milestone is Phase 0: Demo Source + Parser Proof of Concept.**

## 20. Web and replay acceptance requirements

[Product acceptance register](PRODUCT_ACCEPTANCE_UZ.md) is part of this specification. Apply A01–A08 to acquisition and analytics, M01–M03 to match detail, R01–R06 to replay, V01–V08 to rendering and C01–C10 to community and account surfaces. Retain all earlier release gates. Observed external prices and policies are examples only. Track this extension separately from the original 56 roadmap items.

[Settings S01–S10 and the nine-stage delivery sequence](SETTINGS_AUDIT_UZ.md) refine identity, integrations, privacy, appearance, notifications and sessions. These checks are mandatory for the relevant stages.


## 2026-12-18 · UI

[Ichki menyular, qabul mezonlari va lokal sinov](UI_AUDIT_UZ.md). Avval UI tekshiriladi. C03 asosiy turnirlar sahifasi API orqali professional natijalarni ko‘rsatadi. C04 yaratish interfeysi bu sahifadan chiqariladi.
