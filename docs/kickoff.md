# Foundation review · 27 December 2026

Technical Handover v1.0 controls product decisions. Development Kickoff Pack v1.0
controls sequencing. Initial schema and visual treatment are drafts.

## Current relationships

```mermaid
erDiagram
    USERS ||--o| CUSTOMER_PROFILES : owns
    USERS ||--o{ USER_ROLES : holds
    ROLES ||--o{ USER_ROLES : grants
    USERS ||--o{ AUDIT_LOGS : generates
```

The migration seeds CUSTOMER and SUPER_ADMIN. Email is the prototype login.
The profile shares its user key. Matric numbers are trimmed, uppercased and unique.
The demo-v1 optional wording is “Send me order updates on WhatsApp.”
A null opt-in timestamp means no consent. Times are stored in UTC.
The audit log currently records registration, admin creation and successful sign-in.

## Proposed ordering relationships for review

```mermaid
erDiagram
    PRODUCTS ||--o{ PRODUCT_UNITS : offers
    PRODUCT_UNITS ||--o{ PRICE_VERSIONS : records
    PRODUCT_UNITS ||--o{ SOURCES : has
    SUPPLIERS ||--o{ SOURCES : supplies
    SOURCES ||--o{ STOCK_CONFIRMATIONS : confirms
    WINDOWS ||--o{ ORDERS : groups
    USERS ||--o{ ORDERS : places
    ORDERS ||--|{ ORDER_ITEMS : contains
    PRICE_VERSIONS ||--o{ ORDER_ITEMS : snapshots
    ORDERS ||--o{ PAYMENT_ATTEMPTS : receives
    PAYMENT_ATTEMPTS ||--o{ PAYMENT_EVENTS : tracks
    SUPPLIERS ||--o{ PROCUREMENT_LINES : fills
    PROCUREMENT_LINES ||--o{ ALLOCATIONS : distributes
    ORDER_ITEMS ||--o{ ALLOCATIONS : receives
    ORDERS ||--o{ PACKAGES : packs
    PACKAGES ||--o{ HANDOVER_TOKENS : issues
```

Use decimal quantities and NGN amounts. Enforce the five-minute cutoff in Lagos time
on the server. Freeze prices at checkout. One paid master order drives supplier
totals and customer packing sheets through allocations. Keep supplier details
private. Default to one package per order. Require authorized confirmation
for single-use QR handover. In-app notices precede optional WhatsApp delivery.

## Open work

| Priority | Owner | Target | Open item |
|---|---|---|---|
| High | Engineering | Sprint 0 | Verify Termux install, MariaDB migration, MySQL CI and mobile layout |
| High | Product | Sprint 0 | Review wireframe, full journey and ERD, confirm service identity |
| High | Engineering | Sprint 1 | Login throttling, recovery, consent management, session revocation, expanded audit, structured logs and API contracts |
| High | Engineering | Sprint 2 | Catalogue, private suppliers, price versions, stock and windows |
| High | Product | Before checkout launch | Approve schedule, fees, markup, grace, cancellations, refunds, substitutions and pickup |
| High | Engineering | Later sprints | Orders, Paystack, reconciliation, three operational views, packing, QR, notifications and reports |
| Launch blocker | Product and operations | Before launch | Verification, policies, provider setup, HTTPS, monitoring, restore drill, device tests and all handover acceptance gates |
