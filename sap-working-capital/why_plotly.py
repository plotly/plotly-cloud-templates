"""
"Why Plotly" drawer + "View source" link, shared by every app in plotly-cloud-templates.

    from why_plotly import add_why_plotly
    ...
    app.layout = ...
    add_why_plotly(app, "<this app's folder name>")

By default the "View source" and "Why Plotly" buttons float bottom-left. To put them
in the app's own header instead:

    from why_plotly import add_why_plotly, header_buttons
    header = ...[..., *header_buttons("<folder>", className="my-header-link")]...
    add_why_plotly(app, "<folder>", floating=False)

Self-contained: the stylesheet is injected into the page by add_why_plotly, it only
uses plain Dash HTML components plus one clientside callback (ids prefixed "wp-"),
so it works with any component library, theme, layout function or multi-page app.

SOURCE OF TRUTH: shared_components/why_plotly.py at the repo root. Each app carries a
copy because Plotly Cloud deploys an app folder on its own. Edit the shared file, then
run `python shared_components/sync.py` to update every app. Don't edit app copies.
"""

import re

from dash import Input, Output, clientside_callback, html

REPO_URL = "https://github.com/plotly/plotly-cloud-templates"

# ---------------------------------------------------------------------------
# Content
# ---------------------------------------------------------------------------

TITLE = "Why Plotly: a production platform IT can govern"
INTRO = (
    "Dash Enterprise is the secure production platform for organizations scaling AI-powered app "
    "development. Domain experts at your organisation get one consistent way to deploy and run the data "
    "apps that improve decisions and workflows. IT keeps full control over who can access them, what they "
    "can reach and the resources they use."
)
CHECKS = [
    "Runs in your cloud or air-gapped",
    "SSO: Entra ID · Okta · SAML · OIDC · LDAP",
]
TRUST_URL = "https://plotly.com/security/"

QA_TITLE = "The questions IT, security and risk will ask, answered"
QA_INTRO = "Every point below is a platform capability, so each new app inherits it without extra code."
QA = [
    ("Identity & access", "Who can sign in, and who sees what?", [
        "Single sign-on through your identity provider: Entra ID, Okta, Ping, SAML 2.0, OIDC or LDAP / Active Directory.",
        "Three roles: everyone is a viewer, licensed users build and deploy, admins run the platform. Map them to your IdP groups.",
        "New apps start Restricted. The platform checks access before a request reaches the app, so there is no login code to write or audit.",
    ]),
    ("Infrastructure & data", "Where does it run, and does our data leave?", [
        "One Helm install into a single namespace of your existing EKS, AKS or GKE cluster. No dedicated cluster needed.",
        "Apps, users and data stay in your network, with fully air-gapped installs supported.",
        "Apps reach databases and buckets through Kubernetes workload identity, so no credentials sit in code.",
    ]),
    ("Application security", "Is the code and runtime hardened?", [
        "App images in your private container registry; app code in your GitHub organisation under your review rules.",
        "Read-only filesystems, seccomp profiles, and no sudo or privilege escalation by default.",
        "Independent penetration testing; the summary and security pack are available via trust.plotly.com.",
    ]),
    ("AI agents (MCP)", "What can AI agents reach?", [
        "MCP is off for every app until its owner or an admin turns it on.",
        "Agents sign in as a real user and get exactly that user's access, nothing more.",
        "So teams can point Claude or Copilot at governed apps instead of exporting data to them.",
    ]),
    ("Continuity", "What happens when something breaks?", [
        "Scheduled and on-demand backups to your own S3, Azure Blob or GCS bucket, optionally encrypted before upload.",
        "Backups include SSO settings, users and groups; apps redeploy automatically after a restore.",
        "Backup, restore and app operations run as durable workflows that resume after a node failure.",
    ]),
    ("Cost & capacity", "Can one app take down the rest?", [
        "Admins set CPU and memory limits per app, workspace and database; owners cannot raise their own.",
        "An app that exceeds its memory limit is stopped, not left to starve the cluster.",
        "Autoscaling runs only within the minimum and maximum replica counts you set.",
    ]),
    ("Audit & lifecycle", "Can we see everything, and what happens when people leave?", [
        "One App Manager lists every app with its owner, co-owners, access groups, logs and viewer analytics.",
        "Every deployment is a git commit with an author and a timestamp.",
        "Admins transfer one or all of a leaver's apps, with databases, access and settings intact. No orphaned apps.",
    ]),
    ("Licensing", "What does it cost as adoption grows?", [
        "No per-viewer fees: anyone in the company can use an app once it's shared.",
        "Seats only for the people who build and own apps.",
        "One platform for hundreds of apps, instead of one infrastructure project per app.",
    ]),
]

STEPS_TITLE = "How an app goes from idea to governed production"
STEPS = [
    ("Build", "In Plotly Studio, an AI coding tool or a browser workspace. It's all standard Python."),
    ("Deploy", "git push or one click. The platform builds the container, so there's no Dockerfile or ticket."),
    ("Restrict", "The app is private by default. The owner shares it with IdP groups."),
    ("Operate", "Admins see usage, limits, logs and owners in one console."),
    ("Extend to AI", "Optionally switch on MCP. Agents inherit the same access rules."),
]

ROLES_TITLE = "Roles at a glance"
ROLES = [
    ("viewer", "Everyone who signs in (default)",
     "View the apps they have been granted, via the Portal or a direct link."),
    ("licensed_user", "People who build apps (one seat each)",
     "Create, deploy and own apps, workspaces, databases and data sources; share with groups; enable MCP."),
    ("admin", "Platform team",
     "Manage users, seats, resource limits, backups and access policy; transfer app ownership."),
]

DEPLOY_TITLE = "Where it can run"
DEPLOY = [
    ("Plotly Cloud", "Fully managed. This demo runs here. Live in minutes, with no infrastructure to run."),
    ("Your cloud (VPC)", "Dash Enterprise on your AKS, EKS or GKE cluster. Data never leaves your tenancy."),
    ("Behind your firewall", "Dash Enterprise in your private network, including air-gapped, for regulated data."),
]

COMPARE_TITLE = "Dashboards vs DIY vs a governed app platform"
COMPARE_COLS = ["Power BI / Tableau", "DIY: AI-generated apps, self-hosted", "Plotly Dash Enterprise"]
COMPARE = [
    ("Analytics logic",
     "DAX and Power Query. Python visuals render as static images in a sandbox.",
     "Anything Python can do.",
     "Anything Python can do, running live in callbacks that re-run on every interaction."),
    ("Build speed",
     "Fast for standard reports; custom logic hits a ceiling quickly.",
     "Very fast with AI coding assistants (Claude, Copilot, Cursor).",
     "Equally fast: AI coding tools, Plotly Studio and browser-based App Workspaces all produce standard Dash code."),
    ("Getting to production",
     "Publish to the Power BI Service.",
     "Every app becomes its own infra project: Docker, Kubernetes, TLS, reverse proxy, patching.",
     "One-click deploy. Containerised and served for you, in Plotly Cloud or on your own Kubernetes (AKS, EKS, GKE)."),
    ("Authentication",
     "Entra ID.",
     "Hand-rolled per app, and audited per app.",
     "Configured once at platform level: Entra ID, Okta, SAML, LDAP. Every app inherits it."),
    ("Licensing as adoption grows",
     "Per-user (Pro / PPU) or capacity SKUs.",
     "'Free' until you count the engineers running it.",
     "No per-viewer fees. Seats are only for people who build apps."),
    ("Knowing what's running",
     "Workspace administration.",
     "Shadow apps on laptops, VMs and personal cloud accounts.",
     "App Manager: every app's owner, access groups, logs, env vars and viewer analytics in one place."),
    ("Data residency & security",
     "Microsoft cloud tenancy.",
     "Depends on whoever built it.",
     "Runs in your VPC or behind your firewall. SOC 2 Type II, ISO 27001 / 27701 / 42001; pentest report via trust.plotly.com."),
]

FOOTNOTE = (
    "Capabilities as documented for Dash Enterprise 6.3 (dash.plotly.com/dash-enterprise). Security "
    "documentation and the penetration-test summary are available on request via trust.plotly.com."
)

# ---------------------------------------------------------------------------
# Icons (inline SVG paths so no icon library is needed)
# ---------------------------------------------------------------------------

_GITHUB_SVG = (
    "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16' fill='white'>"
    "<path d='M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49"
    "-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82"
    ".72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15"
    "-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82"
    " 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48"
    " 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z'/></svg>"
)


# Certification badges, embedded as WebP data URIs so this file stays self-contained.
# Regenerate from the source PNGs at ~144px if they change.
BADGE_LOGOS = [
    ("AICPA SOC 2 Type II", "data:image/webp;base64,"
     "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"),
    ("ISO 27001", "data:image/webp;base64,"
     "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"
     "xNpb8sMwW1/m/xBYAAAAAA=="),
    ("ISO 27701", "data:image/webp;base64,"
     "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"
     "veVRlEYTwy+h/451XYJlPVis7vAAAAA="),
    ("ISO 42001", "data:image/webp;base64,"
     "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"
     "AAAA"),
]

# ---------------------------------------------------------------------------
# Styles (all scoped under .wp-*)
# ---------------------------------------------------------------------------

CSS = """
/* Reset: host apps often style *, h1-h3, li, button globally; keep the drawer identical everywhere. */
.wp-root, .wp-root * {
  font-family: "Inter", system-ui, -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif !important;
  text-transform: none !important;
  letter-spacing: normal !important;
  box-sizing: border-box;
  text-shadow: none !important;
}
.wp-root ul { list-style: disc outside !important; margin: 0; }
.wp-root ol { list-style: none !important; margin: 0; }
.wp-root li { margin: 0; padding: 0; background: none; border: 0; }
.wp-root li::before, .wp-root li::marker { color: inherit; }
.wp-root .wp-eyebrow, .wp-root .wp-card-kicker {
  text-transform: uppercase !important;
  letter-spacing: 0.06em !important;
}
.wp-root .wp-title { letter-spacing: -0.01em !important; }
.wp-root code { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace !important; }

.wp-root {
  --wp-brand: #5a4fcf;
  --wp-brand-2: #7a6ff0;
  --wp-ink: #16181d;
  --wp-ink-2: #4b5160;
  --wp-muted: #6f7686;
  --wp-line: #e4e6ec;
  --wp-soft: #f5f5fb;
  --wp-surface: #ffffff;
  font-family: "Inter", system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
}

/* Floating buttons */

.wp-fabs {
  position: fixed;
  left: 16px;
  bottom: 16px;
  z-index: 2400;
  display: flex;
  gap: 8px;
}

.wp-root .wp-fab {
  border: 0;
  margin: 0;
  display: inline-flex;
  align-items: center;
  gap: 7px;
  height: 36px;
  padding: 0 14px;
  border-radius: 999px;
  font-family: inherit;
  font-size: 13px;
  font-weight: 600;
  line-height: 1;
  color: #fff;
  text-decoration: none;
  cursor: pointer;
  box-shadow: 0 4px 14px rgba(20, 20, 40, 0.18);
  transition: transform 0.15s ease, box-shadow 0.15s ease;
  user-select: none;
}

.wp-fab:hover {
  transform: translateY(-1px);
  box-shadow: 0 6px 18px rgba(20, 20, 40, 0.24);
  color: #fff;
}

.wp-fab-dark { background: #24292f; }
.wp-fab-brand { background: linear-gradient(135deg, var(--wp-brand), var(--wp-brand-2)); }
.wp-icon { width: 16px; height: 16px; display: block; }
.wp-spark { font-size: 13px; }

.wp-fab:focus-visible, .wp-close:focus-visible {
  outline: 2px solid var(--wp-brand);
  outline-offset: 2px;
}

/* Drawer */

.wp-backdrop {
  position: fixed;
  inset: 0;
  z-index: 2500;
  background: rgba(15, 17, 26, 0.45);
  opacity: 0;
  pointer-events: none;
  transition: opacity 0.2s ease;
  margin: 0;
}

.wp-drawer {
  position: fixed;
  top: 0;
  right: 0;
  bottom: 0;
  z-index: 2501;
  width: min(760px, 100vw);
  display: flex;
  flex-direction: column;
  background: var(--wp-surface);
  color: var(--wp-ink);
  box-shadow: -12px 0 40px rgba(15, 17, 26, 0.25);
  transform: translateX(100%);
  visibility: hidden;
  transition: transform 0.25s ease, visibility 0s linear 0.25s;
  text-align: left;
  font-size: 14px;
  line-height: 1.5;
}

.wp-is-open .wp-backdrop { opacity: 1; pointer-events: auto; }
.wp-is-open .wp-drawer {
  transform: none;
  visibility: visible;
  transition: transform 0.25s ease, visibility 0s;
}
.wp-is-open .wp-fabs { display: none; }

.wp-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 16px;
  border-bottom: 1px solid var(--wp-line);
  flex: none;
}

.wp-src {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 6px 12px;
  border-radius: 6px;
  background: #24292f;
  color: #fff;
  font-weight: 600;
  font-size: 13px;
  text-decoration: none;
}
.wp-src:hover { background: #000; color: #fff; }

.wp-close {
  border: 0;
  background: transparent;
  padding: 0;
  width: 32px;
  height: 32px;
  display: grid;
  place-items: center;
  border-radius: 6px;
  font-size: 24px;
  line-height: 1;
  color: var(--wp-ink-2);
  cursor: pointer;
  margin: 0;
}
.wp-close:hover { background: var(--wp-soft); }

.wp-scroll {
  overflow-y: auto;
  padding: 0 28px 28px;
}

.wp-drawer h2, .wp-drawer h3, .wp-drawer p, .wp-drawer ul, .wp-drawer ol { margin: 0; }

.wp-hero {
  margin: 0 -28px 8px;
  padding: 28px 28px 24px;
  background: linear-gradient(160deg, #f2f0ff 0%, #ffffff 70%);
  border-bottom: 1px solid var(--wp-line);
}

.wp-eyebrow {
  color: var(--wp-brand);
  font-weight: 700;
  font-size: 12px;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  margin-bottom: 6px;
}

.wp-title {
  font-size: 24px;
  line-height: 1.2;
  font-weight: 750;
  letter-spacing: -0.01em;
  color: var(--wp-ink);
}

.wp-intro {
  margin-top: 10px !important;
  color: var(--wp-ink-2);
  font-size: 15px;
  max-width: 62ch;
}

.wp-logos {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 14px;
  margin-top: 16px;
}

.wp-logo { height: 64px; width: auto; display: block; }

.wp-checks {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 24px;
  margin-top: 16px;
  color: var(--wp-ink-2);
  font-size: 14px;
}

.wp-check { display: inline-flex; align-items: center; gap: 8px; }
.wp-check-mark { color: var(--wp-brand); font-weight: 700; }

.wp-hero .wp-ctas { margin-top: 20px; }

.wp-drawer section { margin-top: 28px; }

.wp-h {
  font-size: 16px;
  font-weight: 700;
  color: var(--wp-ink);
  margin-bottom: 10px !important;
}

.wp-muted { color: var(--wp-muted); margin: -4px 0 12px !important; }

.wp-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}

.wp-card {
  border: 1px solid var(--wp-line);
  border-radius: 10px;
  padding: 14px 16px;
  background: var(--wp-surface);
}

.wp-card-kicker {
  color: var(--wp-brand);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.05em;
  text-transform: uppercase;
}

.wp-card-q {
  font-weight: 650;
  margin: 2px 0 8px;
}

.wp-card ul {
  padding-left: 18px;
  color: var(--wp-ink-2);
  font-size: 13px;
}
.wp-card li + li { margin-top: 5px; }

.wp-steps {
  list-style: none;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 8px;
}

.wp-steps li {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px;
  border-radius: 10px;
  background: var(--wp-soft);
  font-size: 13px;
  color: var(--wp-ink-2);
}
.wp-steps li b { display: block; color: var(--wp-ink); font-size: 14px; }

.wp-step-n {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  background: var(--wp-brand);
  color: #fff;
  font-weight: 700;
  font-size: 12px;
}

.wp-table-wrap { overflow-x: auto; }

.wp-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}

.wp-table th, .wp-table td {
  text-align: left;
  vertical-align: top;
  padding: 9px 10px;
  border-bottom: 1px solid var(--wp-line);
  color: var(--wp-ink-2);
}

.wp-table thead th {
  color: var(--wp-ink);
  font-weight: 700;
  border-bottom: 2px solid var(--wp-line);
}

.wp-table tbody th { color: var(--wp-ink); font-weight: 650; white-space: nowrap; }
.wp-table code {
  background: var(--wp-soft);
  padding: 1px 6px;
  border-radius: 4px;
  font-size: 12px;
  color: #3d3497;
}

.wp-compare { min-width: 640px; }
.wp-compare .wp-us { background: #f4f2ff; color: var(--wp-ink); }
.wp-compare thead .wp-us { color: var(--wp-brand); }

.wp-deploys {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}

.wp-deploy {
  border: 1px solid var(--wp-line);
  border-radius: 10px;
  padding: 14px;
  font-size: 13px;
  color: var(--wp-ink-2);
}
.wp-deploy b { display: block; color: var(--wp-ink); font-size: 14px; margin-bottom: 4px; }

.wp-ctas {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 28px;
}

.wp-cta {
  display: inline-flex;
  align-items: center;
  height: 40px;
  padding: 0 18px;
  border-radius: 8px;
  background: var(--wp-brand);
  color: #fff;
  font-weight: 650;
  text-decoration: none;
}
.wp-cta:hover { background: #4a40b8; color: #fff; }
.wp-cta-ghost { background: transparent; color: var(--wp-brand); border: 1px solid #d9d5fb; }
.wp-cta-ghost:hover { background: var(--wp-soft); color: var(--wp-brand); }

.wp-foot {
  margin-top: 20px !important;
  color: var(--wp-muted);
  font-size: 12px;
}

/* Header buttons (header_buttons): the app's className supplies the look; this only
   neutralises <button> defaults and lays out icon + label. Lives outside .wp-root. */
.wp-hbtn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  background: transparent;
  font-family: inherit;
  line-height: inherit;
  color: inherit;
  cursor: pointer;
  text-decoration: none;
  white-space: nowrap;
}
.wp-hbtn-default {
  padding: 6px 12px;
  border: 1px solid currentColor;
  border-radius: 8px;
  font-size: 14px;
  font-weight: 600;
}
.wp-hbtn-gh {
  width: 16px;
  height: 16px;
  flex: none;
  background: currentColor;
  -webkit-mask: var(--wp-gh) center / contain no-repeat;
  mask: var(--wp-gh) center / contain no-repeat;
}

/* dash_ai_analyst's "Ask AI" bar spans the bottom of narrow screens; sit above it. */
@media (max-width: 767px) {
  body:has(#_dash-ai-analyst-container) .wp-fabs { bottom: 56px; }
}

@media (max-width: 640px) {
  .wp-hbtn-label { display: none; }
  .wp-scroll { padding: 0 16px 24px; }
  .wp-hero { margin: 0 -16px 8px; padding: 20px 16px; }
  .wp-logo { height: 52px; }
  .wp-grid, .wp-deploys { grid-template-columns: 1fr; }
  .wp-steps { grid-template-columns: 1fr; }
  .wp-steps li { flex-direction: row; align-items: flex-start; }
  .wp-step-n { flex: none; }
  .wp-fabs { left: 12px; bottom: 12px; }
}
"""


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------

def _h(text):
    return html.H3(text, className="wp-h")


def trial_url(app_dir):
    """Free-trial link tagged with this app's name, lowercase with hyphens."""
    slug = re.sub(r"[^a-z0-9]+", "-", app_dir.lower()).strip("-")
    return f"https://plotly.com/free-trial/?source=plotly&medium=demo-app&content={slug}"


def _ctas(app_dir):
    return html.Div(
        [
            html.A("Request a free trial", href=trial_url(app_dir), target="_blank",
                   rel="noopener", className="wp-cta"),
            html.A("Security & trust center", href=TRUST_URL, target="_blank",
                   rel="noopener", className="wp-cta wp-cta-ghost"),
        ],
        className="wp-ctas",
    )


def _drawer_body(app_dir):
    return [
        html.Div(
            [
                html.Div("Plotly Dash Enterprise", className="wp-eyebrow"),
                html.H2(TITLE, className="wp-title"),
                html.P(INTRO, className="wp-intro"),
                html.Div(
                    [html.Img(src=src, alt=alt, title=alt, className="wp-logo") for alt, src in BADGE_LOGOS],
                    className="wp-logos",
                ),
                html.Div(
                    [html.Span([html.Span("✓", className="wp-check-mark"), html.Span(c)], className="wp-check")
                     for c in CHECKS],
                    className="wp-checks",
                ),
                _ctas(app_dir),
            ],
            className="wp-hero",
        ),
        html.Section(
            [
                _h(QA_TITLE),
                html.P(QA_INTRO, className="wp-muted"),
                html.Div(
                    [
                        html.Div(
                            [
                                html.Div(area, className="wp-card-kicker"),
                                html.Div(question, className="wp-card-q"),
                                html.Ul([html.Li(p) for p in points]),
                            ],
                            className="wp-card",
                        )
                        for area, question, points in QA
                    ],
                    className="wp-grid",
                ),
            ]
        ),
        html.Section(
            [
                _h(STEPS_TITLE),
                html.Ol(
                    [
                        html.Li([html.Span(str(i), className="wp-step-n"),
                                 html.Div([html.B(name), html.Span(desc)])])
                        for i, (name, desc) in enumerate(STEPS, 1)
                    ],
                    className="wp-steps",
                ),
            ]
        ),
        html.Section(
            [
                _h(ROLES_TITLE),
                html.Div(
                    html.Table(
                        [
                            html.Thead(html.Tr([html.Th("Role"), html.Th("Who"), html.Th("Can")])),
                            html.Tbody([
                                html.Tr([html.Td(html.Code(r)), html.Td(who), html.Td(can)])
                                for r, who, can in ROLES
                            ]),
                        ],
                        className="wp-table",
                    ),
                    className="wp-table-wrap",
                ),
            ]
        ),
        html.Section(
            [
                _h(DEPLOY_TITLE),
                html.Div(
                    [html.Div([html.B(name), html.Span(desc)], className="wp-deploy") for name, desc in DEPLOY],
                    className="wp-deploys",
                ),
            ]
        ),
        html.Section(
            [
                _h(COMPARE_TITLE),
                html.Div(
                    html.Table(
                        [
                            html.Thead(html.Tr([html.Th("")] + [
                                html.Th(c, className="wp-us" if i == len(COMPARE_COLS) - 1 else None)
                                for i, c in enumerate(COMPARE_COLS)
                            ])),
                            html.Tbody([
                                html.Tr([html.Th(row[0], scope="row")] + [
                                    html.Td(cell, className="wp-us" if i == len(row) - 2 else None)
                                    for i, cell in enumerate(row[1:])
                                ])
                                for row in COMPARE
                            ]),
                        ],
                        className="wp-table wp-compare",
                    ),
                    className="wp-table-wrap",
                ),
            ]
        ),
        _ctas(app_dir),
        html.P(FOOTNOTE, className="wp-foot"),
    ]


def source_url(app_dir):
    return f"{REPO_URL}/tree/main/{app_dir}"


def header_buttons(app_dir, className="wp-hbtn-default"):
    """[View source link, Why Plotly button] to place in an app's own header.

    Pass the app's header-link class as className so they match its other header links,
    and call add_why_plotly(app, app_dir, floating=False) so the floating pair is not added.
    """
    gh = html.Span(className="wp-hbtn-gh", style={"--wp-gh": f'url("{_GITHUB_SVG}")'})
    return [
        html.A([gh, html.Span("View source", className="wp-hbtn-label")], href=source_url(app_dir),
               target="_blank", rel="noopener", title="See this app's code on GitHub",
               className=f"wp-hbtn {className}"),
        html.Button([html.Span("✦"), html.Span("Why Plotly", className="wp-hbtn-label")], id="wp-open",
                    n_clicks=0, title="Why Plotly", className=f"wp-hbtn {className}"),
    ]


def why_plotly_component(app_dir, floating=True):
    """The drawer, plus (if floating) the bottom-left "View source" + "Why Plotly" buttons.

    app_dir: this app's folder name in the plotly-cloud-templates repo, used
    for the GitHub link. With floating=False the app must render header_buttons().
    """
    src = source_url(app_dir)
    github_icon = html.Img(src=_GITHUB_SVG, alt="", className="wp-icon")
    fabs = html.Div(
        [
            html.A(
                [github_icon, html.Span("View source")],
                href=src, target="_blank", rel="noopener", className="wp-fab wp-fab-dark",
                title="See this app's code on GitHub",
            ),
            html.Button(
                [html.Span("✦", className="wp-spark"), html.Span("Why Plotly")],
                id="wp-open", n_clicks=0, className="wp-fab wp-fab-brand",
            ),
        ],
        className="wp-fabs",
    )
    return html.Div(
        [
            *([fabs] if floating else []),
            html.Div(id="wp-backdrop", n_clicks=0, className="wp-backdrop"),
            html.Aside(
                [
                    html.Div(
                        [
                            html.A([github_icon, html.Span("This app on GitHub")],
                                   href=src, target="_blank", rel="noopener", className="wp-src"),
                            html.Button("×", id="wp-close", n_clicks=0, className="wp-close", title="Close"),
                        ],
                        className="wp-bar",
                    ),
                    html.Div(_drawer_body(app_dir), className="wp-scroll"),
                ],
                className="wp-drawer",
                role="dialog",
                **{"aria-label": "Why Plotly"},
            ),
        ],
        id="wp-root",
        className="wp-root",
    )


clientside_callback(
    """
    function () {
        const open = dash_clientside.callback_context.triggered_id === "wp-open";
        return open ? "wp-root wp-is-open" : "wp-root";
    }
    """,
    Output("wp-root", "className"),
    Input("wp-open", "n_clicks"),
    Input("wp-close", "n_clicks"),
    Input("wp-backdrop", "n_clicks"),
    prevent_initial_call=True,
)


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def add_why_plotly(app, app_dir, floating=True):
    """Add the drawer, source link and styles to `app`. Call once, after app.layout is set.

    app_dir: this app's folder name in the repo, used for the GitHub link.
    floating: False when the app renders header_buttons() in its own header instead.
    """
    extra = why_plotly_component(app_dir, floating)
    layout = app.layout

    def wrap(content):
        # display: contents keeps the wrapper out of the host app's CSS layout.
        return html.Div([content, extra], style={"display": "contents"})

    if callable(layout):
        app.layout = lambda *args, **kwargs: wrap(layout(*args, **kwargs))
    else:
        app.layout = wrap(layout)

    # Dash snapshots a layout function into validation_layout the first time it is set,
    # before this wrapper existed, so add the drawer ids to it too.
    if app.validation_layout is not None:
        app.validation_layout = html.Div([app.validation_layout, extra])

    original_interpolate = app.interpolate_index

    def interpolate_index(**kwargs):
        kwargs["css"] = kwargs.get("css", "") + f"<style>{CSS}</style>"
        return original_interpolate(**kwargs)

    app.interpolate_index = interpolate_index
    return app
