"""Design tokens and CSS for the PropertyOps Operations workspace."""

OPERATIONS_CSS = r"""
<style>
:root {
  --ink: #102a2a;
  --muted: #617574;
  --canvas: #eef4f1;
  --surface: rgba(255, 255, 255, 0.88);
  --surface-strong: #ffffff;
  --line: rgba(20, 71, 66, 0.12);
  --emerald: #0f766e;
  --emerald-bright: #18a999;
  --emerald-soft: #dff5ed;
  --navy: #123340;
  --amber: #f1a94e;
  --danger: #c45c55;
  --shadow: 0 18px 55px rgba(20, 58, 54, 0.10);
}

html, body, [class*="css"] {
  font-family: Inter, ui-sans-serif, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
}

.stApp {
  color: var(--ink);
  background:
    radial-gradient(circle at 5% 0%, rgba(70, 188, 161, 0.18), transparent 30%),
    radial-gradient(circle at 92% 8%, rgba(241, 169, 78, 0.14), transparent 28%),
    linear-gradient(145deg, #f7faf8 0%, var(--canvas) 46%, #e9f1ef 100%);
}

.stApp::before {
  content: "";
  position: fixed;
  inset: 0;
  pointer-events: none;
  opacity: .28;
  background-image: linear-gradient(rgba(15, 118, 110, .035) 1px, transparent 1px),
                    linear-gradient(90deg, rgba(15, 118, 110, .035) 1px, transparent 1px);
  background-size: 42px 42px;
  mask-image: linear-gradient(to bottom, black, transparent 78%);
}

[data-testid="stHeader"], [data-testid="stToolbar"], #MainMenu, footer {
  display: none !important;
}

[data-testid="stAppViewContainer"] > .main {
  overflow: visible;
}

.block-container {
  max-width: 1440px;
  padding: 1.2rem 2rem 7rem !important;
}

.ops-topbar {
  min-height: 70px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 6px 18px;
  border-bottom: 1px solid var(--line);
  margin-bottom: 22px;
}

.st-key-screen_navigation { display:flex; justify-content:center; margin:-7px 0 18px; }
.st-key-screen_navigation [data-testid="stRadio"] > div[role="radiogroup"] {
  display:inline-flex; gap:4px; padding:4px; border-radius:15px;
  background:rgba(255,255,255,.72); border:1px solid rgba(15,118,110,.12);
  box-shadow:0 8px 24px rgba(28,69,64,.06);
}
.st-key-screen_navigation [data-testid="stRadio"] label {
  min-width:108px; justify-content:center; padding:7px 13px; border-radius:11px;
  color:var(--muted); font-size:11px; font-weight:720; transition:all .18s ease;
}
.st-key-screen_navigation [data-testid="stRadio"] label[data-selected="true"] {
  color:white; background:linear-gradient(145deg,var(--navy),var(--emerald));
  box-shadow:0 7px 17px rgba(15,91,85,.17);
}
.st-key-screen_navigation [data-testid="stRadioOption"] > div > div > div:first-child { display:none; }

.brand-lockup, .profile-lockup, .scope-line, .status-row, .citation-row {
  display: flex;
  align-items: center;
}

.brand-mark {
  width: 42px;
  height: 42px;
  display: grid;
  place-items: center;
  border-radius: 14px;
  margin-right: 12px;
  color: white;
  font-weight: 800;
  font-size: 18px;
  background: linear-gradient(145deg, var(--navy), var(--emerald));
  box-shadow: 0 12px 28px rgba(15, 118, 110, .24);
}

.brand-name { font-weight: 790; font-size: 20px; letter-spacing: -.35px; }
.brand-sub { color: var(--muted); font-size: 12px; margin-top: 2px; letter-spacing: .08em; text-transform: uppercase; }

.profile-lockup { gap: 12px; }
.profile-text { text-align: right; }
.profile-name { font-size: 13px; font-weight: 720; }
.profile-role { color: var(--muted); font-size: 11px; margin-top: 2px; }
.profile-avatar {
  width: 40px; height: 40px; display: grid; place-items: center;
  border-radius: 50%; color: var(--navy); font-weight: 800;
  background: linear-gradient(145deg, #fff1d9, #f3b761);
  border: 3px solid rgba(255,255,255,.8);
  box-shadow: 0 8px 24px rgba(77, 69, 47, .14);
}

.protection-pill {
  display: inline-flex; align-items: center; gap: 7px;
  padding: 8px 12px; border-radius: 999px; margin-right: 8px;
  font-size: 11px; font-weight: 750; color: #075e55;
  background: var(--emerald-soft); border: 1px solid rgba(15,118,110,.13);
}
.protection-pill::before { content: ""; width: 7px; height: 7px; border-radius: 50%; background: #16a085; box-shadow: 0 0 0 5px rgba(22,160,133,.11); }

.st-key-assignment_switcher {
  margin-bottom: 12px;
  padding: 13px 14px 12px;
  border-radius: 19px;
  color: var(--navy);
  background: rgba(255,255,255,.82);
  border: 1px solid rgba(15,118,110,.13);
  box-shadow: 0 11px 28px rgba(28,69,64,.07);
  backdrop-filter: blur(16px);
}
.switcher-kicker {
  color: var(--emerald); font-size: 9px; font-weight: 820;
  text-transform: uppercase; letter-spacing: .13em;
}
.switcher-copy { color: var(--muted); font-size: 10px; margin: 3px 0 8px; }
.st-key-assignment_switcher [data-testid="stSelectbox"] { margin-bottom: 0; }
.st-key-assignment_switcher [data-baseweb="select"] > div {
  min-height: 42px;
  border-radius: 13px;
  border-color: rgba(15,118,110,.17);
  background: rgba(245,250,248,.96);
  color: var(--navy);
  font-size: 11px;
  box-shadow: inset 0 1px 0 rgba(255,255,255,.85);
}

.context-rail {
  position: relative;
  display: flex;
  flex-direction: column;
  border-radius: 26px;
  padding: 23px;
  background: linear-gradient(155deg, rgba(14, 53, 61, .97), rgba(17, 77, 72, .96));
  color: #f5fffc;
  box-shadow: 0 24px 65px rgba(17, 55, 57, .19);
  overflow: hidden;
  min-height: 540px;
}
.context-rail::after {
  content: ""; position: absolute; width: 260px; height: 260px; border-radius: 50%;
  right: -130px; top: -120px; background: radial-gradient(circle, rgba(58,205,170,.28), transparent 65%);
}
.eyebrow { color: #9ed9cb; text-transform: uppercase; letter-spacing: .13em; font-size: 10px; font-weight: 800; }
.rail-title { font-size: 22px; line-height: 1.16; font-weight: 760; letter-spacing: -.4px; margin: 9px 0 5px; }
.rail-address { color: rgba(232, 250, 245, .61); font-size: 12px; line-height: 1.5; max-width: 260px; }

.asset-card {
  position: relative; z-index: 1; margin-top: 22px; padding: 17px;
  border-radius: 20px; background: rgba(255,255,255,.075);
  border: 1px solid rgba(255,255,255,.11); backdrop-filter: blur(14px);
}
.asset-card-head { display: flex; align-items: center; gap: 13px; }
.asset-orb {
  width: 48px; height: 48px; border-radius: 16px; display: grid; place-items: center;
  background: linear-gradient(145deg, rgba(255,255,255,.18), rgba(255,255,255,.07));
  border: 1px solid rgba(255,255,255,.16); font-size: 22px;
}
.asset-name { font-weight: 730; font-size: 14px; }
.asset-model { color: #a8ded2; font-size: 11px; margin-top: 3px; letter-spacing: .04em; }
.asset-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 11px; margin-top: 16px; }
.asset-stat { padding: 10px 11px; border-radius: 13px; background: rgba(4,28,31,.20); }
.asset-stat-label { color: rgba(222,246,240,.55); font-size: 9px; text-transform: uppercase; letter-spacing: .1em; }
.asset-stat-value { color: #f4fffc; font-size: 11px; font-weight: 650; margin-top: 4px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

.security-stack { margin-top: 22px; }
.security-row { display: flex; align-items: center; gap: 11px; padding: 10px 1px; border-bottom: 1px solid rgba(255,255,255,.08); }
.security-icon { width: 25px; height: 25px; display: grid; place-items: center; border-radius: 9px; color: #7ee0c8; background: rgba(46,192,156,.13); font-size: 12px; }
.security-label { font-size: 11px; font-weight: 650; }
.security-detail { color: rgba(222,246,240,.48); font-size: 9px; margin-top: 2px; }

.rail-footer {
  position: relative; left: auto; right: auto; bottom: auto;
  margin-top: auto;
  padding-top: 17px; border-top: 1px solid rgba(255,255,255,.09);
  color: rgba(229,248,243,.55); font-size: 10px; line-height: 1.55;
}

.workspace-card,
.st-key-operations_workspace {
  min-height: 630px;
  border-radius: 28px;
  padding: 30px 34px 26px;
  background: var(--surface);
  border: 1px solid rgba(255,255,255,.82);
  box-shadow: var(--shadow);
  backdrop-filter: blur(18px);
}
.st-key-operations_workspace { padding: 30px 34px 26px; }
.workspace-kicker { color: var(--emerald); text-transform: uppercase; letter-spacing: .13em; font-size: 10px; font-weight: 820; }
.workspace-title { font-size: clamp(28px, 3.2vw, 44px); line-height: 1.05; max-width: 720px; letter-spacing: -1.6px; font-weight: 790; margin: 10px 0 10px; color: var(--navy); }
.workspace-intro { color: var(--muted); max-width: 680px; font-size: 14px; line-height: 1.65; }

.capability-strip { display: flex; gap: 8px; flex-wrap: wrap; margin: 18px 0 6px; }
.capability-chip { padding: 7px 10px; border-radius: 999px; background: rgba(15,118,110,.075); color: #28645e; font-size: 10px; font-weight: 690; border: 1px solid rgba(15,118,110,.1); }

.st-key-chat_scroll {
  margin-top: 18px;
  padding: 8px 14px 14px;
  border: 1px solid rgba(15,118,110,.13);
  border-radius: 22px;
  background: linear-gradient(145deg, rgba(248,252,250,.88), rgba(238,247,244,.68));
  box-shadow: inset 0 1px 0 rgba(255,255,255,.9), 0 9px 28px rgba(32,75,69,.045);
  scrollbar-width: thin;
  scrollbar-color: rgba(34,108,101,.34) transparent;
}
.st-key-chat_scroll::-webkit-scrollbar { width: 7px; }
.st-key-chat_scroll::-webkit-scrollbar-track { background: transparent; margin: 13px 0; }
.st-key-chat_scroll::-webkit-scrollbar-thumb {
  background: rgba(34,108,101,.30);
  border: 2px solid transparent;
  border-radius: 999px;
  background-clip: padding-box;
}
.st-key-chat_scroll::-webkit-scrollbar-thumb:hover { background-color: rgba(34,108,101,.50); }
.message-user { display: flex; justify-content: flex-end; margin: 18px 0; }
.message-user > div { max-width: 76%; padding: 13px 16px; border-radius: 18px 18px 5px 18px; background: linear-gradient(145deg, var(--navy), #195e60); color: white; font-size: 13px; line-height: 1.55; box-shadow: 0 10px 25px rgba(18,51,64,.13); }
.answer-card { margin: 14px 0 22px; padding: 20px 20px 17px; border-radius: 21px; background: rgba(255,255,255,.91); border: 1px solid var(--line); box-shadow: 0 11px 30px rgba(25,63,58,.07); }
.answer-head { display:flex; justify-content:space-between; align-items:center; margin-bottom: 13px; }
.answer-agent { display:flex; align-items:center; gap:9px; color:var(--navy); font-size:12px; font-weight:760; }
.answer-agent-mark { width:28px; height:28px; display:grid; place-items:center; border-radius:10px; color:white; background:linear-gradient(145deg,var(--emerald),var(--emerald-bright)); font-size:11px; }
.answer-status { padding:5px 9px; border-radius:999px; color:#09665a; background:var(--emerald-soft); font-size:9px; font-weight:780; text-transform:uppercase; letter-spacing:.08em; }
.answer-status.warn { color:#8a5b1f; background:#fff1d8; }
.answer-status.denied { color:#8a2f2a; background:#fbe2df; border:1px solid #f2c8c4; }
.answer-status.fail { color:#8c413d; background:#fce7e5; }
.answer-copy { color:#324d4b; font-size:13px; line-height:1.72; }
.citation-wrap { margin-top:15px; padding-top:13px; border-top:1px solid var(--line); }
.citation-label { color:var(--muted); font-size:9px; text-transform:uppercase; letter-spacing:.1em; font-weight:800; margin-bottom:8px; }
.citation-row { gap:8px; flex-wrap:wrap; }
.citation-pill { display:inline-flex; align-items:center; gap:6px; max-width:100%; padding:7px 9px; border-radius:10px; color:#28645e; background:#eef8f5; border:1px solid #d8eee8; font-size:9px; font-weight:650; }

.empty-orbit { margin: 12px 0 18px; padding: 23px; border: 1px dashed rgba(15,118,110,.20); border-radius: 18px; background: linear-gradient(135deg, rgba(223,245,237,.43), rgba(255,255,255,.35)); }
.empty-title { font-size:14px; font-weight:750; color:var(--navy); }
.empty-copy { margin-top:6px; max-width:600px; color:var(--muted); font-size:12px; line-height:1.55; }

div[data-testid="stButton"] > button {
  width: 100%; min-height: 44px; border-radius: 14px;
  color: #285d58; background: rgba(255,255,255,.76);
  border: 1px solid rgba(15,118,110,.13);
  font-size: 11px; font-weight: 680; text-align: left;
  box-shadow: 0 8px 22px rgba(32,75,69,.05);
  transition: all .18s ease;
}
div[data-testid="stButton"] > button:hover {
  color: var(--emerald); border-color: rgba(15,118,110,.35);
  transform: translateY(-1px); box-shadow: 0 10px 25px rgba(32,75,69,.10);
}

.st-key-ask_form { margin-top: 20px; padding-top: 16px; border-top: 1px solid var(--line); }
.st-key-ask_form [data-testid="stTextInputRootElement"] {
  min-height: 46px; border-radius: 15px !important;
  border: 1px solid rgba(15,118,110,.18) !important;
  background: rgba(255,255,255,.95) !important;
  box-shadow: 0 12px 34px rgba(26,67,61,.09) !important;
}
.st-key-ask_form input { color: var(--ink) !important; font-size: 12px !important; }
.st-key-ask_form div[data-testid="stFormSubmitButton"] > button {
  min-height: 46px; text-align:center; justify-content:center;
  padding-left: .45rem; padding-right: .45rem;
  color:white; border:0; background:linear-gradient(145deg,var(--navy),var(--emerald));
  box-shadow:0 11px 25px rgba(15,91,85,.17);
}

[data-testid="stExpander"] { border:1px solid var(--line) !important; border-radius:16px !important; background:rgba(255,255,255,.58) !important; }
.trace-grid { display:grid; grid-template-columns:repeat(3,1fr); gap:9px; margin:9px 0 13px; }
.trace-stat { padding:10px; border-radius:12px; background:#f4f8f7; }
.trace-stat b { display:block; color:var(--navy); font-size:13px; }
.trace-stat span { color:var(--muted); font-size:9px; }
.timeline-item { display:flex; gap:10px; padding:8px 2px; }
.timeline-dot { width:9px; height:9px; margin-top:4px; border-radius:50%; background:var(--emerald-bright); box-shadow:0 0 0 4px rgba(24,169,153,.10); flex:0 0 auto; }
.timeline-dot.blocked { background:var(--amber); }
.timeline-dot.failed { background:var(--danger); }
.timeline-title { color:var(--navy); font-size:10px; font-weight:720; }
.timeline-detail { color:var(--muted); font-size:9px; margin-top:2px; }
.correlation { margin-top:9px; color:#78908e; font-size:9px; font-family:ui-monospace,SFMono-Regular,Menlo,monospace; }

[data-testid="stStatusWidget"] { border-radius: 18px !important; border: 1px solid var(--line) !important; background: rgba(255,255,255,.88) !important; }

.st-key-evaluation_workspace { padding-bottom:60px; }
.evaluation-hero {
  display:flex; align-items:center; justify-content:space-between; gap:30px; padding:32px 34px;
  border-radius:28px; overflow:hidden; position:relative; color:#f4fffc;
  background:linear-gradient(135deg,#102f3d 0%,#145a56 70%,#197b6e 100%);
  box-shadow:0 24px 65px rgba(17,55,57,.18);
}
.evaluation-hero::after { content:""; position:absolute; width:330px; height:330px; right:-120px; top:-190px; border-radius:50%; background:radial-gradient(circle,rgba(83,224,190,.32),transparent 66%); }
.evaluation-kicker { color:#9ee4d3; font-size:10px; font-weight:820; text-transform:uppercase; letter-spacing:.14em; }
.evaluation-title { max-width:720px; margin:10px 0 8px; font-size:clamp(29px,3.2vw,44px); line-height:1.05; font-weight:790; letter-spacing:-1.5px; }
.evaluation-intro { max-width:760px; color:rgba(235,252,247,.65); font-size:12px; line-height:1.6; }
.release-seal { position:relative; z-index:1; flex:0 0 176px; padding:18px; border-radius:19px; background:rgba(255,255,255,.10); border:1px solid rgba(255,255,255,.16); backdrop-filter:blur(14px); }
.release-seal span { display:block; color:rgba(238,253,249,.66); font-size:9px; text-transform:uppercase; letter-spacing:.09em; }
.release-seal b { display:block; margin-top:7px; color:#8ff0d4; font-size:25px; letter-spacing:.04em; }
.release-seal.blocked b { color:#ffbaae; }
.quality-note { display:flex; gap:11px; align-items:center; margin:13px 0 18px; padding:12px 16px; border-radius:15px; color:#425e5b; background:rgba(255,255,255,.72); border:1px solid var(--line); font-size:10px; line-height:1.5; }
.quality-note b { color:var(--navy); }
.quality-dot { width:9px; height:9px; flex:0 0 auto; border-radius:50%; background:var(--amber); box-shadow:0 0 0 5px rgba(241,169,78,.13); }
.eval-stat { min-height:116px; padding:17px; border-radius:19px; background:rgba(255,255,255,.82); border:1px solid rgba(15,118,110,.11); box-shadow:0 11px 30px rgba(25,63,58,.055); }
.eval-stat-label { color:var(--muted); font-size:9px; font-weight:780; text-transform:uppercase; letter-spacing:.08em; }
.eval-stat-value { margin:7px 0 3px; color:var(--navy); font-size:27px; line-height:1; font-weight:800; letter-spacing:-.8px; }
.eval-stat-detail { color:#78908e; font-size:9px; }
.criteria-panel { margin-top:17px; padding:20px; border-radius:22px; background:rgba(255,255,255,.70); border:1px solid var(--line); }
.criteria-head span { color:var(--emerald); font-size:9px; font-weight:820; text-transform:uppercase; letter-spacing:.12em; }
.criteria-head h2 { margin:4px 0 14px; color:var(--navy); font-size:18px; letter-spacing:-.35px; }
.criteria-grid { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:9px; }
.criterion { min-height:90px; padding:13px 14px; border-radius:14px; background:rgba(242,248,246,.82); border:1px solid rgba(15,118,110,.08); }
.criterion b { display:block; color:#24544f; font-size:13px; }
.criterion span { display:block; margin-top:5px; color:var(--muted); font-size:11px; line-height:16px; }
.section-heading { display:flex; align-items:end; justify-content:space-between; gap:30px; margin:34px 2px 15px; }
.section-heading span { color:var(--emerald); font-size:9px; font-weight:820; text-transform:uppercase; letter-spacing:.12em; }
.section-heading h2 { margin:5px 0 0; color:var(--navy); font-size:22px; letter-spacing:-.5px; }
.section-heading p { max-width:410px; margin:0; color:var(--muted); font-size:10px; line-height:1.5; text-align:right; }
.section-heading.compact { margin-top:30px; }
.retrieval-card { min-height:202px; padding:19px; border-radius:21px; background:rgba(255,255,255,.84); border:1px solid rgba(15,118,110,.11); box-shadow:0 12px 32px rgba(24,67,61,.055); }
.retrieval-card-head { display:flex; justify-content:space-between; align-items:center; color:var(--navy); }
.retrieval-card-head span { font-size:13px; font-weight:760; }
.retrieval-card-head b { font-size:18px; }
.metric-bar { height:7px; margin:13px 0 17px; border-radius:999px; overflow:hidden; background:#e8f0ee; }
.metric-bar i { display:block; height:100%; border-radius:inherit; background:linear-gradient(90deg,var(--emerald),#41cbaa); }
.mode-sparse .metric-bar i { background:linear-gradient(90deg,#d98a35,#f1b661); }
.mode-hybrid .metric-bar i { background:linear-gradient(90deg,#274c77,#4aa5a0); }
.retrieval-grid { display:grid; grid-template-columns:1fr 1fr; gap:12px 10px; }
.retrieval-grid div { padding-top:9px; border-top:1px solid var(--line); }
.retrieval-grid span { display:block; color:var(--muted); font-size:8px; text-transform:uppercase; letter-spacing:.06em; }
.retrieval-grid b { display:block; margin-top:3px; color:#315956; font-size:11px; }
.behavior-card { min-height:93px; display:flex; align-items:center; gap:12px; padding:14px; border-radius:18px; background:rgba(255,255,255,.76); border:1px solid var(--line); }
.behavior-ring { width:48px; height:48px; display:grid; place-items:center; flex:0 0 auto; border-radius:50%; color:#0b6c61; background:#e4f6f0; border:5px solid #c9ede2; font-size:11px; font-weight:800; }
.behavior-card b { display:block; color:var(--navy); font-size:12px; }
.behavior-card span { display:block; margin-top:3px; color:var(--muted); font-size:9px; line-height:1.4; }
.security-gates { display:grid; grid-template-columns:1.3fr repeat(4,1fr); gap:9px; align-items:stretch; margin-top:14px; padding:10px; border-radius:20px; color:white; background:linear-gradient(145deg,#153944,#195e59); }
.security-gate-title { display:flex; align-items:center; padding:10px 13px; color:#b3e9dc; font-size:12px; font-weight:730; }
.gate-chip { padding:10px 12px; border-radius:13px; background:rgba(255,255,255,.075); }
.gate-chip b { display:block; color:#91ecd4; font-size:18px; }
.gate-chip span { display:block; margin-top:2px; color:rgba(238,253,249,.57); font-size:9px; }
.cases-heading { margin-bottom:12px; }
.cases-heading span { font-size:10px; }
.cases-heading h2 { font-size:23px; }
.evaluation-case { display:grid; grid-template-columns:65px minmax(0,1fr) minmax(190px,.58fr); gap:14px; align-items:center; margin-bottom:8px; padding:13px 15px; border-radius:17px; background:rgba(255,255,255,.79); border:1px solid var(--line); box-shadow:0 7px 22px rgba(25,63,58,.035); }
.evaluation-case.failed { background:#fff8f1; border-color:#efd5b4; }
.case-status { width:52px; padding:6px 0; border-radius:999px; color:#087064; background:#e0f5ee; text-align:center; font-size:9px; font-weight:840; letter-spacing:.08em; }
.evaluation-case.failed .case-status { color:#9a5a1d; background:#ffe9cd; }
.case-main > b { display:block; color:var(--navy); font-size:12px; }
.case-main > span { display:block; margin-top:2px; color:var(--muted); font-size:9px; text-transform:uppercase; letter-spacing:.06em; }
.trajectory { margin-top:6px; overflow:hidden; color:#316661; font-size:10px; white-space:nowrap; text-overflow:ellipsis; }
.case-outcome { display:flex; flex-direction:column; align-items:flex-end; }
.case-outcome span { color:var(--muted); font-size:9px; }
.case-outcome b { margin:2px 0; color:var(--navy); font-size:11px; }
.case-outcome small { max-width:100%; overflow:hidden; color:#879997; font-size:8px; white-space:nowrap; text-overflow:ellipsis; }
.limitation-card { display:flex; gap:15px; margin-top:18px; padding:20px; border-radius:21px; color:#6d4a25; background:linear-gradient(135deg,#fff7e9,#fffaf4); border:1px solid #efd9bc; }
.limitation-mark { width:34px; height:34px; display:grid; place-items:center; flex:0 0 auto; border-radius:11px; color:white; background:var(--amber); font-weight:850; }
.limitation-card span { color:#9b682e; font-size:9px; font-weight:820; text-transform:uppercase; letter-spacing:.1em; }
.limitation-card h3 { margin:4px 0 6px; color:#69461f; font-size:16px; }
.limitation-card p { max-width:880px; margin:0 0 8px; color:#846a4c; font-size:10px; line-height:1.55; }
.limitation-card code { padding:4px 7px; border-radius:7px; color:#8e5520; background:#f7e6cc; font-size:9px; }

.st-key-observability_workspace { min-width:0; overflow-x:clip; padding-bottom:60px; }
.observability-hero {
  display:flex; align-items:center; justify-content:space-between; gap:34px; position:relative; overflow:hidden;
  padding:34px 36px; border-radius:29px; color:#f4fffc;
  background:radial-gradient(circle at 87% -30%,rgba(64,224,188,.25),transparent 34%),linear-gradient(135deg,#0d2937,#134d50 62%,#126b61);
  box-shadow:0 25px 68px rgba(17,55,57,.20);
}
.observability-kicker,.panel-kicker { color:#8fe5d2; font-size:10px; font-weight:820; text-transform:uppercase; letter-spacing:.13em; }
.observability-title { max-width:760px; margin:10px 0 9px; font-size:clamp(30px,3.35vw,46px); line-height:1.03; font-weight:795; letter-spacing:-1.65px; }
.observability-intro { max-width:760px; color:rgba(235,252,247,.67); font-size:13px; line-height:1.65; }
.telemetry-seal { flex:0 0 205px; padding:19px; border-radius:20px; background:rgba(255,255,255,.09); border:1px solid rgba(255,255,255,.16); backdrop-filter:blur(14px); }
.telemetry-seal span { display:block; color:rgba(238,253,249,.63); font-size:9px; font-weight:760; text-transform:uppercase; letter-spacing:.1em; }
.telemetry-seal b { display:block; margin:7px 0 5px; color:#89efd4; font-size:22px; letter-spacing:.04em; }
.telemetry-seal.attention b { color:#ffb6a9; }
.telemetry-seal small { color:rgba(238,253,249,.55); font-size:9px; line-height:1.35; }
.observability-stats { display:grid; grid-template-columns:repeat(4,1fr); gap:11px; margin:15px 0 0; }
.obs-stat { padding:17px 18px; border-radius:19px; background:rgba(255,255,255,.82); border:1px solid rgba(15,118,110,.11); box-shadow:0 11px 30px rgba(25,63,58,.05); }
.obs-stat span { display:block; color:var(--muted); font-size:10px; font-weight:780; text-transform:uppercase; letter-spacing:.07em; }
.obs-stat b { display:block; margin:7px 0 4px; color:var(--navy); font-size:25px; line-height:1; letter-spacing:-.6px; }
.obs-stat small { color:#718987; font-size:10px; }
.observability-heading { display:grid; grid-template-columns:minmax(0,1fr) minmax(280px,.48fr); gap:8px 34px; align-items:end; margin:34px 3px 15px; }
.observability-heading > span { grid-column:1/-1; color:var(--emerald); font-size:10px; font-weight:820; text-transform:uppercase; letter-spacing:.12em; }
.observability-heading h2 { margin:0; color:var(--navy); font-size:23px; letter-spacing:-.55px; }
.observability-heading p { margin:0; color:var(--muted); font-size:11px; line-height:1.55; text-align:right; }
.st-key-trace_lab { padding:16px 18px 12px; border-radius:22px; background:rgba(255,255,255,.82); border:1px solid rgba(15,118,110,.12); box-shadow:0 12px 34px rgba(25,63,58,.055); }
.trace-lab-copy { display:flex; align-items:end; justify-content:space-between; gap:28px; margin-bottom:11px; }
.trace-lab-copy > div > span { display:block; color:var(--emerald); font-size:9px; font-weight:820; text-transform:uppercase; letter-spacing:.12em; }
.trace-lab-copy > div > b { display:block; margin-top:4px; color:var(--navy); font-size:14px; }
.trace-lab-copy p { max-width:570px; margin:0; color:var(--muted); font-size:10px; line-height:1.5; text-align:right; }
.st-key-trace_lab [data-testid="stTextInputRootElement"] { min-height:45px; border-radius:14px !important; border:1px solid rgba(15,118,110,.16) !important; background:#f8fcfa !important; }
.st-key-trace_lab input { color:var(--ink) !important; font-size:12px !important; }
.st-key-trace_lab div[data-testid="stFormSubmitButton"] > button { min-height:45px; justify-content:center; color:white; border:0; background:linear-gradient(145deg,var(--navy),var(--emerald)); }
.agentic-canvas-shell { margin-top:12px; padding:16px 16px 11px; overflow-x:auto; border-radius:25px; color:#ecfbf7; background:radial-gradient(circle at 56% 40%,rgba(31,145,126,.17),transparent 35%),linear-gradient(145deg,#0b2531,#103e43 62%,#124f49); box-shadow:0 20px 55px rgba(17,55,57,.16); scrollbar-width:thin; scrollbar-color:rgba(132,226,205,.35) transparent; }
.canvas-meta { min-width:900px; display:flex; align-items:center; gap:10px; padding:1px 5px 9px; border-bottom:1px solid rgba(255,255,255,.08); }
.canvas-meta span { color:#e5faf4; font-size:10px; font-weight:850; text-transform:uppercase; letter-spacing:.11em; }
.canvas-meta code { padding:5px 9px; border-radius:8px; color:#123f43; background:#d9f5ed; border:1px solid rgba(255,255,255,.42); font-size:11px; font-weight:760; letter-spacing:.01em; }
.canvas-meta b { margin-left:auto; color:rgba(222,248,241,.58); font-size:9px; font-weight:650; }
.agentic-canvas { display:block; min-width:900px; width:100%; height:auto; }
.agent-loop-zone { fill:rgba(89,205,178,.025); stroke:rgba(112,224,199,.18); stroke-width:2; stroke-dasharray:8 9; }
.rag-zone { fill:rgba(0,14,19,.18); stroke:rgba(120,220,200,.14); stroke-width:1.5; }
.loop-title,.rag-title { fill:rgba(152,227,210,.47); font-size:10px; font-weight:800; letter-spacing:1.5px; }
.journey-line { fill:none; stroke:rgba(141,211,197,.13); stroke-width:1.6; marker-end:url(#journey-arrow); transition:stroke .2s ease,stroke-width .2s ease; }
.journey-line.active { stroke:#f5b85d; stroke-width:3; stroke-dasharray:7 9; animation:journey-line-travel .7s linear infinite; }
@keyframes journey-line-travel { to { stroke-dashoffset:-32; } }
#journey-arrow path { fill:rgba(141,211,197,.30); }
.journey-node rect { fill:#163e43; stroke:rgba(191,235,225,.20); stroke-width:1.5; transition:all .2s ease; }
.journey-node .node-label { fill:#e9f8f4; font-size:11px; font-weight:740; }
.journey-node .node-sub { fill:rgba(222,247,241,.47); font-size:8px; }
.journey-node.complete rect { fill:#155d56; stroke:rgba(92,224,191,.62); }
.journey-node.active rect { fill:#785c2b; stroke:#ffd17b; stroke-width:2.5; filter:url(#signal-glow); }
.journey-node.failed rect { fill:#6f3736; stroke:#ff9789; stroke-width:2.5; }
.journey-node.denied rect { fill:#73433a; stroke:#f4a08e; stroke-width:2.5; }
.journey-node[data-node="agent"] rect { fill:#164f4c; stroke:rgba(123,225,202,.54); stroke-width:2.5; stroke-dasharray:5 5; }
.journey-node[data-node="agent"].active rect { fill:#765a2a; stroke:#ffd17b; filter:url(#signal-glow); animation:agent-hub-breathe 1.4s ease-in-out infinite; }
.journey-node[data-node="agent"].complete rect { fill:#0d7568; stroke:#77e0c8; }
.journey-node[data-node="agent"] .node-label { font-size:15px; font-weight:850; letter-spacing:1px; }
@keyframes agent-hub-breathe { 50% { stroke-width:4; } }
.agent-core { fill:#164f4c; stroke:rgba(123,225,202,.54); stroke-width:2; }
.agent-orbit { fill:none; stroke:rgba(120,220,199,.20); stroke-width:1.5; stroke-dasharray:5 7; transform-origin:585px 290px; }
.agent-hub.active .agent-core { fill:#765a2a; stroke:#ffd17b; filter:url(#signal-glow); }
.agent-hub.complete .agent-core { fill:#0d7568; stroke:#77e0c8; }
.agent-hub.failed .agent-core { fill:#703b3a; stroke:#ff9789; }
.agent-hub.active .orbit-one { animation:agent-orbit-clockwise 7s linear infinite; }.agent-hub.active .orbit-two { animation:agent-orbit-counter 5s linear infinite; }
@keyframes agent-orbit-clockwise { to { transform:rotate(360deg); } } @keyframes agent-orbit-counter { to { transform:rotate(-360deg); } }
.agent-label { fill:#f5fffc; font-size:16px; font-weight:850; letter-spacing:1.2px; }.agent-sub { fill:rgba(229,249,244,.58); font-size:9px; }
.canvas-legend { min-width:900px; display:flex; gap:18px; flex-wrap:wrap; padding:9px 5px 2px; border-top:1px solid rgba(255,255,255,.08); }
.canvas-legend span { display:flex; align-items:center; gap:6px; color:rgba(227,248,242,.56); font-size:9px; }
.canvas-legend i { width:8px; height:8px; border-radius:50%; }.legend-live { background:#ffd17b; box-shadow:0 0 9px rgba(255,209,123,.65); }.legend-complete { background:#52d5b6; }.legend-idle { background:#587b79; }.legend-denied { background:#ec8d7d; }
.stack-heading { margin-top:38px; }
.technical-stack-shell { padding:16px 16px 11px; overflow-x:auto; border-radius:25px; color:#ecfbf7; background:radial-gradient(circle at 62% 34%,rgba(31,145,126,.14),transparent 32%),linear-gradient(145deg,#0b2531,#103e43 62%,#124f49); box-shadow:0 20px 55px rgba(17,55,57,.16); scrollbar-width:thin; scrollbar-color:rgba(132,226,205,.35) transparent; }
.stack-meta { min-width:900px; display:flex; align-items:center; justify-content:space-between; padding:2px 6px 10px; border-bottom:1px solid rgba(255,255,255,.08); }
.stack-meta span { color:#e5faf4; font-size:10px; font-weight:850; text-transform:uppercase; letter-spacing:.11em; }
.stack-meta b { color:rgba(222,248,241,.58); font-size:9px; font-weight:650; }
.technical-stack-canvas { display:block; min-width:900px; width:100%; height:auto; }
.stack-runtime-zone { fill:rgba(89,205,178,.025); stroke:rgba(112,224,199,.18); stroke-width:1.6; }
.stack-zone-title { fill:rgba(152,227,210,.55); font-size:10px; font-weight:820; letter-spacing:1.5px; }
.stack-flow-line { fill:none; stroke:#6fdcc2; stroke-width:2; stroke-dasharray:7 9; marker-end:url(#stack-arrow); animation:stack-flow-travel 2.1s linear infinite; }
@keyframes stack-flow-travel { to { stroke-dashoffset:-32; } }
#stack-arrow path { fill:#75d9c3; }
.stack-stage > rect { fill:#163e43; stroke:rgba(191,235,225,.24); stroke-width:1.5; }
.stack-stage-agent > rect { fill:#15534e; stroke:rgba(112,224,199,.48); filter:url(#stack-glow); }
.stack-stage-verifier > rect { fill:#1c4b50; stroke:rgba(127,197,217,.42); }
.stack-stage-output > rect { fill:#17685d; stroke:rgba(111,229,199,.56); }
.stack-stage-kicker { fill:rgba(152,227,210,.52); font-size:7px; font-weight:830; letter-spacing:1px; }
.stack-stage-label { fill:#edf9f6; font-size:12px; font-weight:780; }
.stack-stage-sub { fill:rgba(222,247,241,.55); font-size:7.5px; }
.stack-retrieval-group > rect { fill:rgba(0,14,19,.18); stroke:rgba(120,220,200,.22); stroke-width:1.5; }
.stack-mini-stage > rect { fill:#173f44; stroke:rgba(191,235,225,.18); stroke-width:1.2; }
.stack-mini-fusion > rect { fill:#1b5a53; stroke:rgba(111,229,199,.40); }
.stack-mini-label { fill:#edf9f6; font-size:9px; font-weight:760; }
.stack-mini-sub { fill:rgba(222,247,241,.50); font-size:5.8px; }
.stack-inner-line { fill:none; stroke:rgba(117,217,195,.44); stroke-width:1.4; marker-end:url(#stack-arrow); }
.stack-support-line { fill:none; stroke:rgba(139,207,194,.27); stroke-width:1.4; stroke-dasharray:5 7; }
.stack-support-stage > rect { fill:rgba(255,255,255,.055); stroke:rgba(191,235,225,.14); stroke-width:1.2; }
.stack-support-label { fill:#e8f8f4; font-size:11px; font-weight:760; }
.stack-support-sub { fill:rgba(222,247,241,.49); font-size:7.5px; }
.stack-legend { min-width:900px; display:flex; gap:20px; flex-wrap:wrap; padding:10px 6px 2px; border-top:1px solid rgba(255,255,255,.08); }
.stack-legend span { display:flex; align-items:center; gap:7px; color:rgba(227,248,242,.57); font-size:9px; }
.stack-legend span:last-child { margin-left:auto; }
.stack-legend i { width:18px; height:2px; border-radius:999px; }
.stack-legend-runtime { background:#6fdcc2; box-shadow:0 0 8px rgba(111,220,194,.48); }
.stack-legend-support { border-top:2px dashed rgba(139,207,194,.52); }
.live-stage { display:flex; align-items:center; gap:11px; margin:11px 0 0; padding:10px 13px; border-radius:14px; color:#724f20; background:#fff5df; border:1px solid #eed8ab; }
.live-stage.complete { color:#155b53; background:#e8f7f1; border-color:#cae9df; }
.live-stage-signal { width:9px; height:9px; flex:0 0 auto; border-radius:50%; background:#f0a63e; box-shadow:0 0 0 5px rgba(240,166,62,.12); animation:live-stage-pulse 1.1s ease-in-out infinite; }
.live-stage.complete .live-stage-signal { background:#1dac90; box-shadow:0 0 0 5px rgba(29,172,144,.11); animation:none; }
@keyframes live-stage-pulse { 50% { transform:scale(.72); opacity:.55; } }
.live-stage b { display:block; font-size:11px; }.live-stage small { display:block; margin-top:2px; color:inherit; opacity:.72; font-size:9px; }
.trace-answer-heading { margin:22px 2px 8px; }.trace-answer-heading span { color:var(--emerald); font-size:9px; font-weight:820; text-transform:uppercase; letter-spacing:.12em; }.trace-answer-heading h3 { margin:4px 0 0; color:var(--navy); font-size:18px; }
.pulse-flow { display:flex; align-items:stretch; gap:0; padding:12px; border-radius:24px; background:linear-gradient(145deg,rgba(15,46,57,.98),rgba(15,91,82,.96)); box-shadow:0 18px 50px rgba(19,57,57,.14); }
.pulse-node { min-width:0; flex:1 1 0; padding:15px 14px 14px; border-radius:17px; color:white; background:rgba(255,255,255,.075); border:1px solid rgba(255,255,255,.10); }
.pulse-node-top { display:flex; align-items:center; justify-content:space-between; margin-bottom:12px; }
.pulse-index { color:rgba(222,248,241,.48); font-size:9px; font-family:ui-monospace,SFMono-Regular,Menlo,monospace; }
.pulse-health { width:8px; height:8px; border-radius:50%; background:#52d9b8; box-shadow:0 0 0 5px rgba(82,217,184,.10),0 0 18px rgba(82,217,184,.65); }
.pulse-node.attention .pulse-health { background:#ff8c7c; box-shadow:0 0 0 5px rgba(255,140,124,.11),0 0 18px rgba(255,140,124,.62); }
.pulse-node.idle .pulse-health { background:#8ba5a2; box-shadow:none; }
.pulse-node > b { display:block; min-height:32px; color:#f7fffd; font-size:12px; line-height:1.3; }
.pulse-node > p { min-height:62px; margin:7px 0 12px; color:rgba(225,247,241,.58); font-size:9px; line-height:1.5; }
.pulse-metric { padding-top:9px; border-top:1px solid rgba(255,255,255,.09); color:rgba(229,249,244,.54); font-size:8px; white-space:nowrap; }
.pulse-metric strong { color:#97e9d5; font-size:10px; }
.pulse-link { position:relative; width:27px; flex:0 0 27px; overflow:hidden; }
.pulse-link::before { content:""; position:absolute; left:4px; right:4px; top:50%; height:1px; background:rgba(132,226,205,.26); }
.pulse-link span { position:absolute; top:calc(50% - 3px); left:3px; width:6px; height:6px; border-radius:50%; background:#7be0c8; box-shadow:0 0 12px #7be0c8; animation:propertyops-pulse 2.2s linear infinite; }
@keyframes propertyops-pulse { from { transform:translateX(0); opacity:.25; } 35% { opacity:1; } to { transform:translateX(17px); opacity:.2; } }
.obs-two-column { display:grid; grid-template-columns:1.17fr .83fr; gap:14px; margin-top:16px; }
.security-posture,.outcome-panel,.request-ledger { min-width:0; max-width:100%; overflow:hidden; padding:22px; border-radius:22px; background:rgba(255,255,255,.79); border:1px solid var(--line); box-shadow:0 11px 34px rgba(25,63,58,.05); }
.security-posture .panel-kicker,.outcome-panel .panel-kicker { color:var(--emerald); }
.security-posture h3,.outcome-panel h3,.request-ledger h3 { margin:5px 0 15px; color:var(--navy); font-size:18px; letter-spacing:-.3px; }
.posture-grid { display:grid; grid-template-columns:1fr 1fr; gap:9px; }
.posture-grid > div { padding:12px; border-radius:14px; background:#f0f7f4; border:1px solid rgba(15,118,110,.07); }
.posture-grid span { display:block; color:var(--muted); font-size:9px; text-transform:uppercase; letter-spacing:.06em; }
.posture-grid b { display:block; margin:5px 0 2px; color:#0c7569; font-size:20px; }
.posture-grid b.danger { color:var(--danger); }
.posture-grid small { color:#788d8b; font-size:9px; line-height:1.35; }
.outcome-row { display:grid; grid-template-columns:68px minmax(0,1fr) 22px; gap:9px; align-items:center; margin:10px 0; }
.outcome-row > span { color:var(--muted); font-size:10px; }
.outcome-row > b { color:var(--navy); font-size:11px; text-align:right; }
.outcome-track { height:7px; overflow:hidden; border-radius:999px; background:#e6efec; }
.outcome-track i { display:block; height:100%; min-width:0; border-radius:inherit; background:#20a991; }
.outcome-track i.clarified { background:#5b88a8; }.outcome-track i.abstained { background:#d7a24f; }.outcome-track i.denied { background:#c46b5f; }.outcome-track i.failed { background:#963e3e; }
.request-ledger { margin-top:16px; }
.ledger-head { display:flex; align-items:end; justify-content:space-between; gap:24px; }
.ledger-head > div > span { color:#08685f; font-size:11px; font-weight:850; text-transform:uppercase; letter-spacing:.12em; }
.ledger-head h3 { margin-bottom:0; }
.ledger-head > small { color:var(--muted); font-size:9px; }
.request-row { display:grid; min-width:0; grid-template-columns:90px minmax(0,.6fr) minmax(0,1fr) 72px; gap:13px; align-items:center; margin-top:8px; padding:11px 12px; border-radius:13px; background:rgba(241,247,245,.82); border:1px solid rgba(15,118,110,.065); }
.request-row > * { min-width:0; }
.request-row code { overflow:hidden; padding:5px 8px; border-radius:7px; color:#173f46; background:#e8f2ef; font-size:11px; font-weight:720; white-space:nowrap; text-overflow:ellipsis; }
.request-row > span:not(.request-status) { color:var(--muted); font-size:10px; }
.request-row > b { color:var(--navy); font-size:11px; text-align:right; }
.request-status { padding:5px 7px; border-radius:999px; color:#087064; background:#dff4ed; text-align:center; font-size:8px; font-weight:820; text-transform:uppercase; letter-spacing:.06em; }
.request-status.denied,.request-status.failed { color:#98514a; background:#f9e5e2; }.request-status.clarified,.request-status.abstained { color:#8b6127; background:#fff0d8; }
.observability-empty { padding:18px 0 2px; color:var(--muted); font-size:11px; }
.evaluation-error { padding:28px; border-radius:22px; color:#7e403a; background:#fff2f0; border:1px solid #f0d0cc; }
.evaluation-error-title { margin-bottom:6px; font-size:17px; font-weight:780; }

@media (max-width: 900px) {
  .block-container { padding: 1rem 1rem 7rem !important; }
  [data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] {
    flex-direction: column !important;
    gap: 14px !important;
  }
  [data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
    width: 100% !important;
    flex: 1 1 auto !important;
  }
  .ops-topbar { align-items:flex-start; }
  .profile-text, .protection-pill { display:none; }
  .context-rail { min-height:auto; margin-bottom:14px; }
  .rail-footer { margin-top:22px; }
  .workspace-card, .st-key-operations_workspace { min-height:540px; padding:24px 20px; }
  .trace-grid { grid-template-columns:1fr 1fr; }
  .evaluation-hero { align-items:flex-start; flex-direction:column; }
  .release-seal { width:100%; flex-basis:auto; }
  .security-gates { grid-template-columns:1fr 1fr; }
  .security-gate-title { grid-column:1 / -1; }
  .evaluation-case { grid-template-columns:58px 1fr; }
  .case-outcome { grid-column:2; align-items:flex-start; }
  .criteria-grid { grid-template-columns:1fr 1fr; }
  .observability-hero { align-items:flex-start; flex-direction:column; }
  .telemetry-seal { width:100%; flex-basis:auto; }
  .observability-stats { grid-template-columns:1fr 1fr; }
  .observability-heading { grid-template-columns:1fr; }
  .observability-heading > span { grid-column:auto; }
  .observability-heading p { text-align:left; }
  .trace-lab-copy { align-items:flex-start; flex-direction:column; gap:6px; }
  .trace-lab-copy p { text-align:left; }
  .pulse-flow { display:grid; grid-template-columns:repeat(3,1fr); gap:9px; }
  .pulse-link { display:none; }
  .pulse-node > p { min-height:48px; }
  .obs-two-column { grid-template-columns:1fr; }
}

@media (max-width: 520px) {
  .brand-sub { display:none; }
  .workspace-title { font-size: 29px; letter-spacing: -1px; }
  .asset-grid { grid-template-columns: 1fr; }
  .st-key-ask_form [data-testid="stHorizontalBlock"] { gap: 6px !important; }
  .st-key-ask_form div[data-testid="stFormSubmitButton"] > button { font-size: 10px; }
  .st-key-screen_navigation [data-testid="stRadio"] label { min-width:92px; }
  .evaluation-hero { padding:24px 22px; }
  .evaluation-title { font-size:30px; }
  .section-heading { align-items:flex-start; flex-direction:column; gap:8px; }
  .section-heading p { text-align:left; }
  .security-gates { grid-template-columns:1fr; }
  .security-gate-title { grid-column:auto; }
  .evaluation-case { grid-template-columns:1fr; }
  .case-outcome { grid-column:auto; align-items:flex-start; }
  .criteria-grid { grid-template-columns:1fr; }
  .observability-hero { padding:24px 22px; }
  .observability-title { font-size:30px; }
  .observability-stats { grid-template-columns:1fr; }
  .canvas-meta,.agentic-canvas,.canvas-legend { min-width:820px; }
  .stack-meta,.technical-stack-canvas,.stack-legend { min-width:820px; }
  .stack-legend span:last-child { margin-left:0; }
  .pulse-flow { grid-template-columns:1fr; }
  .pulse-node > b,.pulse-node > p { min-height:0; }
  .posture-grid { grid-template-columns:1fr; }
  .ledger-head { align-items:flex-start; flex-direction:column; gap:5px; }
  .request-row { grid-template-columns:82px minmax(0,1fr); }
  .request-row > span:not(.request-status),.request-row > b { text-align:left; }
}
</style>
"""
