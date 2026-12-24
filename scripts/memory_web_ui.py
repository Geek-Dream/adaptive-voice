#!/usr/bin/env python3
"""独立双栏 Web 管理控制台前端渲染器（紧凑记忆卡片 + 右上角队列死信检视 + 自动化辅助面板 + 统一定制下拉框 + 交互式 SVG 图谱，零外部依赖）。"""
from __future__ import annotations

import json
from typing import Any


def _json_for_script(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


def render_page(snapshot: dict[str, Any]) -> str:
    snap_json = _json_for_script(snapshot)
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Adaptive Memory · 人物肖像与神经网记忆中心</title>
<style>
:root{{
  --bg:#0b1020;--panel:#121931;--card:#17203d;--line:#263258;--line2:#334272;
  --text:#e9eefc;--muted:#9aa8cf;--accent:#5b8cff;--accent2:#38d39f;
  --warn:#f5b74f;--danger:#ff5c72;--purple:#a57bff;--cyan:#39c6e8;--pink:#ff6ec7;
}}
*{{box-sizing:border-box}}
html,body{{margin:0;padding:0;height:100%;background:var(--bg);color:var(--text);font:14px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif}}
button,input,select,textarea{{font:inherit;color:var(--text)}}
.app{{display:grid;grid-template-columns:232px 1fr;min-height:100vh}}
.rail{{background:#0e1529;border-right:1px solid var(--line);padding:20px 14px;display:flex;flex-direction:column;gap:14px}}
.brand{{padding:6px 10px}}
.brand h1{{margin:0;font-size:17px;letter-spacing:.3px;display:flex;align-items:center;gap:8px}}
.brand p{{margin:4px 0 0;font-size:12px;color:var(--muted)}}
.nav-group{{display:flex;flex-direction:column;gap:6px}}
.nav-btn{{display:flex;align-items:center;justify-content:space-between;width:100%;padding:11px 13px;border:1px solid transparent;border-radius:10px;background:transparent;color:var(--muted);cursor:pointer;text-align:left;transition:.15s}}
.nav-btn:hover{{background:#162040;color:var(--text)}}
.nav-btn.active{{background:linear-gradient(135deg,#1d2d5c,#18244a);border-color:#3a5599;color:#fff;font-weight:600}}
.badge{{font-size:11px;padding:2px 8px;border-radius:999px;background:#222e54;color:#bfd0ff;white-space:nowrap}}
.badge.ok{{background:rgba(56,211,159,.18);color:var(--accent2)}}
.badge.warn{{background:rgba(245,183,79,.18);color:var(--warn)}}
.badge.danger{{background:rgba(255,92,114,.22);color:var(--danger)}}
.badge.pink{{background:rgba(255,110,199,.2);color:var(--pink)}}
.badge.purple{{background:rgba(165,123,255,.22);color:#cfb6ff}}
.rail-spacer{{flex:1}}
.main{{display:flex;flex-direction:column;min-width:0}}
.topbar{{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:12px 22px;border-bottom:1px solid var(--line);background:#0d1427;position:sticky;top:0;z-index:20;flex-wrap:wrap}}
.top-left{{display:flex;align-items:center;gap:10px;flex-wrap:wrap}}
.top-right{{display:flex;align-items:center;gap:8px;flex-wrap:wrap}}
.pill{{display:inline-flex;align-items:center;gap:6px;padding:5px 10px;border-radius:999px;background:var(--card);border:1px solid var(--line);font-size:12px;color:var(--muted)}}
.pill.clickable{{cursor:pointer;transition:.15s}}
.pill.clickable:hover{{border-color:var(--accent);color:var(--text);background:#1c294f}}
.pill.has-dead{{border-color:rgba(255,92,114,.8);background:rgba(255,92,114,.14);color:#ffd0d7}}
.path-pill{{max-width:210px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}
.dot{{width:8px;height:8px;border-radius:50%;background:var(--accent2);flex-shrink:0}}
.dot.off{{background:var(--danger)}}
.content{{padding:18px 24px 28px;max-width:1440px;width:100%}}
.view{{display:none}}.view.active{{display:block}}
.subtabs{{display:flex;gap:8px;margin-bottom:16px;flex-wrap:wrap}}
.subtab{{padding:8px 14px;border-radius:9px;border:1px solid var(--line);background:var(--panel);color:var(--muted);cursor:pointer;transition:.15s}}
.subtab:hover{{color:var(--text);border-color:var(--line2)}}
.subtab.active{{background:var(--accent);border-color:var(--accent);color:#fff;font-weight:600}}
.subview{{display:none}}.subview.active{{display:block}}
.grid-2{{display:grid;grid-template-columns:1.18fr 1fr;gap:16px}}
.grid-3{{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}}
@media(max-width:1120px){{.app{{grid-template-columns:1fr}}.grid-2,.grid-3{{grid-template-columns:1fr}}}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px;margin-bottom:16px}}
.card-head{{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:14px;flex-wrap:wrap}}
.card-head h2,.card-head h3{{margin:0;font-size:16px}}
.sec-label{{font-size:12px;font-weight:600;color:#b7c6ee;letter-spacing:.4px;margin:14px 0 10px;display:flex;align-items:center;gap:8px}}
.sec-label::after{{content:"";flex:1;height:1px;background:var(--line)}}
.muted{{color:var(--muted);font-size:12.5px}}
.btn{{padding:7px 13px;border-radius:8px;border:1px solid var(--line2);background:#202d54;color:#fff;cursor:pointer;font-size:13px;transition:.15s}}
.btn:hover{{background:#293a6b}}
.btn.sm{{padding:4px 9px;font-size:12px}}
.btn.primary{{background:var(--accent);border-color:var(--accent)}}
.btn.primary:hover{{background:#4678f5}}
.btn.ok{{background:rgba(56,211,159,.18);border-color:var(--accent2);color:var(--accent2)}}
.btn.danger{{background:rgba(255,92,114,.18);border-color:var(--danger);color:#ff8999}}
.btn:disabled{{opacity:.45;cursor:not-allowed}}

/* 统一美观表单与定制下拉框 */
input[type=text],input[type=number],textarea,select{{
  width:100%;padding:8px 11px;border-radius:9px;border:1px solid var(--line2);
  background:#0f172e;color:var(--text);outline:none;transition:border-color .15s,box-shadow .15s
}}
input[type=text]:focus,input[type=number]:focus,textarea:focus,select:focus{{
  border-color:var(--accent);box-shadow:0 0 0 3px rgba(91,140,255,.18)
}}
select{{
  appearance:none;-webkit-appearance:none;-moz-appearance:none;
  padding-right:34px;cursor:pointer;
  background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='14' height='14' viewBox='0 0 24 24' fill='none' stroke='%239aa8cf' stroke-width='2.2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpolyline points='6 9 12 15 18 9'/%3E%3C/svg%3E");
  background-repeat:no-repeat;background-position:right 11px center;background-size:14px;
}}
select:hover{{border-color:#4b63a6;background-color:#131d3a}}
select option{{background:#121931;color:#e9eefc}}
textarea{{min-height:76px;resize:vertical}}
.field{{margin-bottom:12px}}
.field label{{display:block;font-size:12px;color:var(--muted);margin-bottom:5px}}
.row{{display:flex;gap:10px;align-items:center;flex-wrap:wrap}}

/* 现代滑动开关（Toggle Switch） */
.sw{{display:inline-flex;align-items:center;gap:9px;cursor:pointer;user-select:none;font-size:13px}}
.sw input{{position:absolute;opacity:0;width:0;height:0;pointer-events:none}}
.sw-track{{position:relative;width:40px;height:22px;border-radius:999px;background:#26335c;border:1px solid #394b82;transition:background .18s,border-color .18s,box-shadow .18s;flex-shrink:0}}
.sw-track::after{{content:"";position:absolute;top:2px;left:2px;width:16px;height:16px;border-radius:50%;background:#dbe4ff;transition:transform .18s cubic-bezier(.4,0,.2,1),background .18s;box-shadow:0 1px 4px rgba(0,0,0,.4)}}
.sw input:checked + .sw-track{{background:var(--accent);border-color:#7ea5ff;box-shadow:0 0 10px rgba(91,140,255,.35)}}
.sw input:checked + .sw-track::after{{transform:translateX(18px);background:#fff}}
.sw.danger-sw input:checked + .sw-track{{background:var(--danger);border-color:#ff8a9b;box-shadow:0 0 10px rgba(255,92,114,.4)}}
.sw.ok-sw input:checked + .sw-track{{background:var(--accent2);border-color:#69e8bc;box-shadow:0 0 10px rgba(56,211,159,.35)}}
.sw.sm .sw-track{{width:34px;height:19px}}
.sw.sm .sw-track::after{{width:13px;height:13px}}
.sw.sm input:checked + .sw-track::after{{transform:translateX(15px)}}

.graph-wrap{{position:relative;height:430px;background:radial-gradient(circle at 50% 45%,#142044,#0a0f20);border:1px solid var(--line);border-radius:10px;overflow:hidden}}
svg#neural-svg{{width:100%;height:100%;display:block}}
.graph-legend{{display:flex;gap:10px;flex-wrap:wrap;font-size:12px;color:var(--muted);margin-top:8px}}
.legend-item{{display:inline-flex;align-items:center;gap:5px}}
.legend-dot{{width:10px;height:10px;border-radius:50%;display:inline-block}}

/* 固定高度紧凑记忆列表（铺满下方可用空间，点击弹窗查看详情） */
.mem-scroll-box{{height:calc(100vh - 245px);min-height:580px;overflow-y:auto;padding-right:4px;display:flex;flex-direction:column;gap:8px}}
.mem-compact{{border:1px solid var(--line);border-radius:10px;padding:11px 14px;background:#121b34;cursor:pointer;transition:border-color .15s,background .15s}}
.mem-compact:hover{{border-color:#4b67b5;background:#172242}}
.mem-compact-top{{display:flex;justify-content:space-between;align-items:center;gap:10px}}
.mem-compact-title{{font-weight:600;font-size:14px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:620px}}
.mem-compact-sum{{margin-top:5px;color:#b8c6eb;font-size:12.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}
.mem-compact-meta{{margin-top:5px;display:flex;justify-content:space-between;align-items:center;gap:8px;font-size:11.5px;color:var(--muted)}}

.list-item{{border:1px solid var(--line);border-radius:10px;padding:13px;background:#121b34;margin-bottom:10px}}
.collector-card{{border:1px solid var(--line);border-radius:11px;padding:14px;background:#111a33;display:flex;flex-direction:column;justify-content:space-between;gap:10px;transition:border-color .15s}}
.collector-card.armed{{border-color:rgba(255,92,114,.65);background:linear-gradient(180deg,rgba(255,92,114,.07),#111a33)}}
.collector-card.steward-armed{{border-color:rgba(56,211,159,.6);background:linear-gradient(180deg,rgba(56,211,159,.07),#111a33)}}
.list-item-head{{display:flex;justify-content:space-between;align-items:flex-start;gap:10px;flex-wrap:wrap}}
.list-item-title{{font-weight:600;font-size:14px}}
.list-item-body{{margin:8px 0;white-space:pre-wrap;color:#cfd9f7;font-size:13px}}
.note-box{{background:rgba(245,183,79,.1);border-left:3px solid var(--warn);padding:8px 10px;border-radius:6px;margin-top:8px;font-size:12px}}
.alert-bar{{background:rgba(255,92,114,.14);border:1px solid var(--danger);border-radius:10px;padding:12px 14px;margin-bottom:16px;display:none}}
.alert-bar.show{{display:block}}
table{{width:100%;border-collapse:collapse;font-size:13px}}
th,td{{padding:10px;border-bottom:1px solid var(--line);text-align:left;vertical-align:middle}}
th{{color:var(--muted);font-weight:500}}
.modal-mask{{position:fixed;inset:0;background:rgba(4,7,18,.78);display:none;align-items:center;justify-content:center;z-index:100;padding:16px}}
.modal-mask.show{{display:flex}}
.modal{{background:var(--panel);border:1px solid var(--line2);border-radius:14px;max-width:600px;width:100%;padding:22px;box-shadow:0 24px 64px rgba(0,0,0,.55);max-height:88vh;overflow-y:auto}}
.modal.wide{{max-width:780px}}
.danger-modal{{border:2px solid var(--danger)}}
.danger-icon{{width:44px;height:44px;border-radius:50%;background:rgba(255,92,114,.2);border:2px solid var(--danger);color:var(--danger);font-size:24px;font-weight:800;display:flex;align-items:center;justify-content:center;flex-shrink:0}}
.toast{{position:fixed;right:22px;bottom:22px;background:#1d2b57;border:1px solid var(--accent);padding:10px 15px;border-radius:9px;box-shadow:0 10px 28px rgba(0,0,0,.4);display:none;z-index:120}}
.toast.show{{display:block}}
</style>
</head>
<body>
<div class="app">
  <aside class="rail">
    <div class="brand">
      <h1>🧠 Adaptive Memory</h1>
      <p>零 MCP · 纯文件神经网记忆系统</p>
    </div>
    <div class="nav-group">
      <button class="nav-btn active" data-nav="portrait" onclick="switchMain('portrait')">
        <span>👤 人物肖像与图谱</span>
        <span class="badge" id="nav-nodes-badge">0</span>
      </button>
      <button class="nav-btn" data-nav="memory" onclick="switchMain('memory')">
        <span>🗂️ 全局记忆中心</span>
        <span class="badge" id="nav-mem-badge">0</span>
      </button>
    </div>
    <div class="rail-spacer"></div>
    <button class="btn danger" id="close-web-btn" onclick="closeConsole()">完成并关闭 Web 服务</button>
  </aside>

  <main class="main">
    <header class="topbar">
      <div class="top-left">
        <strong id="page-title">人物肖像与神经网图谱</strong>
        <span class="pill"><span class="dot" id="write-dot"></span><span id="write-pill-txt">写入正常</span></span>
        <span class="pill"><span class="dot" id="portrait-dot"></span><span id="portrait-pill-txt">肖像开启</span></span>
      </div>
      <div class="top-right">
        <button class="pill clickable" id="top-daemon-pill" onclick="openQueueInspector()" title="点击查看异步队列与死信详情，支持主动重发与强制写入">
          <span class="dot" id="daemon-dot"></span>
          <span id="top-daemon-txt">队列守护 加载中...</span>
        </button>
        <button class="pill clickable path-pill" id="top-path-pill" onclick="copyStoragePath()" title="点击复制本地记忆存储目录">📁 ...</button>
        <button class="btn sm" onclick="refreshAll()">刷新</button>
        <button class="btn sm ok" onclick="exportBundle()">导出备份</button>
        <button class="btn sm" id="gear-btn" onclick="openSetupModal(false)" title="安装 / 重装 / 卸载与 Agent 接入管理">⚙️</button>
      </div>
    </header>

    <div class="content">
      <div class="alert-bar" id="global-alert-bar"></div>

      <!-- ===================== 视角 1：人物肖像 ===================== -->
      <section class="view active" id="view-portrait">
        <div class="card">
          <div class="card-head" style="margin-bottom:0">
            <div>
              <h2>人物肖像总控开关</h2>
              <div class="muted">关闭后立即禁止所有 Agent 记录和注入任何个人生活、健康、喜好与人际肖像信息。</div>
            </div>
            <div class="row" style="gap:18px">
              <label class="sw ok-sw"><input type="checkbox" id="chk-portrait-enabled" onchange="savePortraitQuick()"><span class="sw-track"></span><span>开启人物肖像系统</span></label>
              <label class="sw"><input type="checkbox" id="chk-silent-health" onchange="savePortraitQuick()"><span class="sw-track"></span><span>健康/情绪后台静默归档</span></label>
              <label class="sw"><input type="checkbox" id="chk-auto-care" onchange="savePortraitQuick()"><span class="sw-track"></span><span>Agent 自主情境关怀</span></label>
              <label class="sw danger-sw"><input type="checkbox" id="chk-l2-portrait" onchange="onToggleL2Portrait(this)"><span class="sw-track"></span><span>🔒 允许 L2 高敏肖像</span></label>
            </div>
          </div>
        </div>

        <div class="grid-2">
          <!-- 交互式多跳人物关系拓扑图 -->
          <div class="card">
            <div class="card-head">
              <div>
                <h3>人物肖像关系拓扑图（纯人际多跳网状 · 可拖拽）</h3>
                <div class="muted">仅记录与人相关的网状关系（如 朋友→朋友1→搞笑图片，朋友1↔朋友2 互相认识）；绝不混入代码与业务。</div>
              </div>
              <div class="row">
                <button class="btn sm" onclick="openEdgeModal()">🔗 连接两节点</button>
                <button class="btn sm primary" onclick="openNodeModal()">+ 新增节点</button>
              </div>
            </div>
            <div class="graph-wrap">
              <svg id="neural-svg" viewBox="0 0 700 430"></svg>
            </div>
            <div class="graph-legend">
              <span class="legend-item"><i class="legend-dot" style="background:#5b8cff"></i>用户核心</span>
              <span class="legend-item"><i class="legend-dot" style="background:#a57bff"></i>关系分组(朋友/家人)</span>
              <span class="legend-item"><i class="legend-dot" style="background:#38d39f"></i>具体人物</span>
              <span class="legend-item"><i class="legend-dot" style="background:#39c6e8"></i>互动/事件</span>
              <span class="legend-item"><i class="legend-dot" style="background:#ff6ec7"></i>兴趣/听歌</span>
              <span class="legend-item"><i class="legend-dot" style="background:#ff5c72"></i>健康关注</span>
              <span class="legend-item"><i class="legend-dot" style="background:#f5b74f"></i>作息习惯</span>
            </div>
            <div id="node-inspector" class="list-item" style="margin-top:12px;display:none"></div>
          </div>

          <!-- 核心画像 + 灵活 Agent 自主关怀（不写死任何具体关心行为） -->
          <div class="card">
            <div class="card-head">
              <div>
                <h3>L0 / L1 个人档案与 Agent 自主关怀</h3>
                <div class="muted">不写死固定行为（休息/喝水/别久坐/去洗手间/看手机/听歌等全由 Agent 按情景自选）。</div>
              </div>
              <button class="btn primary" onclick="savePortraitProfile()">保存画像</button>
            </div>
            <div class="row">
              <div class="field" style="flex:1"><label>固定称呼</label><input type="text" id="p-nickname"></div>
              <div class="field" style="flex:1"><label>职业/角色定位</label><input type="text" id="p-role"></div>
            </div>
            <div class="field"><label>语言与沟通风格</label><textarea id="p-style"></textarea></div>
            <div class="field"><label>工作与协作铁律</label><textarea id="p-rules"></textarea></div>
            <div class="field">
              <label>Agent 自主情境关怀分寸</label>
              <select id="p-care-style">
                <option value="gentle_brief">温和简短（交付完技术结论后顺带一句，不啰嗦）</option>
                <option value="warm_proactive">贴心私人管家（体察情绪、作息、健康与放松方式主动照应）</option>
                <option value="fatigue_only">克制静默（仅明显熬夜、不适或高压疲惫时才开口）</option>
              </select>
            </div>
            <div class="field" style="margin-bottom:0">
              <label>自主关怀参考原则与禁忌（由 Agent 自行结合上下文灵活决策）</label>
              <textarea id="p-care-guide"></textarea>
            </div>
          </div>
        </div>

        <!-- 个人生活喜好与常用播放器（低权重后台沉淀） -->
        <div class="card">
          <div class="card-head">
            <div>
              <h3>🎵 个人生活喜好与常用播放器（低权重后台沉淀）</h3>
              <div class="muted">在用户正常工作时后台静默记录曲目、播放次数与常用播放器偏好，权重极低、绝不抢占主线排错或改代码任务。</div>
            </div>
            <button class="btn sm primary" onclick="openMusicModal()">+ 手动记一条</button>
          </div>
          <div id="players-bar" class="row" style="margin-bottom:10px"></div>
          <div id="music-list" class="row" style="align-items:stretch"></div>
        </div>

        <!-- 按 Agent 细粒度授权矩阵 -->
        <div class="card">
          <div class="card-head">
            <div>
              <h3>按 Agent 肖像权限隔离矩阵</h3>
              <div class="muted">精细控制 Codex / Claude / Antigravity / OpenCode 等每个 Agent 能否访问肖像、自主关怀与高敏等级。</div>
            </div>
            <button class="btn primary" onclick="saveAgentAcl()">保存 Agent 权限</button>
          </div>
          <table>
            <thead>
              <tr><th>Agent</th><th>开放肖像</th><th>最高授权等级</th><th>允许自主情境关怀</th><th>允许后台静默采集</th><th>允许 L2 高敏</th></tr>
            </thead>
            <tbody id="acl-tbody"></tbody>
          </table>
        </div>

        <!-- 分级扩展采集与高敏权限控制（9 项） -->
        <div class="card">
          <div class="card-head" style="margin-bottom:8px">
            <div>
              <h3>扩展采集与高敏权限细项授权（macOS / Windows 跨平台独立进程隔离）</h3>
              <div class="muted" id="collector-live-status">正在读取跨平台采集器实时状态...</div>
            </div>
            <div class="row">
              <button class="btn sm ok" onclick="collectorCtrl('start')">启动采集器</button>
              <button class="btn sm" onclick="collectorCtrl('once')">立即采一次</button>
              <button class="btn sm danger" onclick="collectorCtrl('stop')">停止采集器</button>
            </div>
          </div>
          <div class="sec-label">🌱 贴心私人管家 · 生活节律与兴趣感知（低中风险 · 3s–5s 确认）</div>
          <div class="grid-3" id="collectors-steward"></div>
          <div class="sec-label" style="color:#ff9ba8">🔒 高敏权限 · 深度系统、通讯与极密隐私采集（高危至最高危 · 6s–12s 递增倒计时 + 红色警告）</div>
          <div class="grid-3" id="collectors-sensitive"></div>
        </div>
      </section>

      <!-- ===================== 视角 2：全局记忆中心 ===================== -->
      <section class="view" id="view-memory">
        <div class="subtabs">
          <button class="subtab active" data-sub="items" onclick="switchSub('items')">📚 多 Agent 共享记忆</button>
          <button class="subtab" data-sub="lessons" onclick="switchSub('lessons')">🛠️ 代码错题本</button>
          <button class="subtab" data-sub="audits" onclick="switchSub('audits')">🧾 防背锅变更账本</button>
          <button class="subtab" data-sub="automations" onclick="switchSub('automations')">⚡ 自动化任务 (<span id="auto-tab-cnt">0</span>)</button>
          <button class="subtab" data-sub="daemon" onclick="switchSub('daemon')">⚙️ 守护 · 符号协议 · 权限</button>
        </div>

        <!-- 子视图 1：多 Agent 共享记忆（紧凑列表 + 点击查看详情） -->
        <div class="subview active" id="sub-items">
          <div class="card" style="padding:14px">
            <div class="row" style="justify-content:space-between">
              <div class="row" style="flex:1">
                <input type="text" id="mem-search" placeholder="搜索标题、摘要、标签..." style="max-width:250px" onkeydown="if(event.key==='Enter')loadMemories()">
                <select id="mem-filter-agent" style="max-width:155px" onchange="loadMemories()">
                  <option value="">全部来源 Agent</option>
                  <option value="claude">Claude Code</option>
                  <option value="codex">Codex</option>
                  <option value="antigravity">Antigravity</option>
                  <option value="opencode">OpenCode</option>
                  <option value="manual">手动新增</option>
                </select>
                <select id="mem-filter-status" style="max-width:165px" onchange="loadMemories()">
                  <option value="">全部验证状态</option>
                  <option value="verified">已验证 (verified)</option>
                  <option value="unverified">待验证</option>
                  <option value="disputed">存疑 (有纠错备注)</option>
                </select>
                <button class="btn" onclick="loadMemories()">搜索</button>
              </div>
              <div class="row">
                <button class="btn primary" onclick="openMemModal()">+ 新增记忆</button>
                <button class="btn" onclick="openTrashModal()">回收站 (<span id="trash-cnt">0</span>)</button>
              </div>
            </div>
          </div>
          <div class="card" style="padding:14px">
            <div class="row" style="justify-content:space-between;margin-bottom:10px">
              <span class="muted">简洁摘要视图：点击任意卡片或「查看详情」弹出完整正文与跨 Agent 备注。</span>
              <span class="muted" id="mem-count-label"></span>
            </div>
            <div id="mem-list" class="mem-scroll-box"></div>
          </div>
        </div>

        <!-- 子视图 2：代码错题本 -->
        <div class="subview" id="sub-lessons">
          <div class="card">
            <div class="card-head">
              <div>
                <h3>代码错题本与已验证优解库</h3>
                <div class="muted">只有标记「已验证（verified）」的优解才会被高权自动注入，杜绝错误记忆污染正确代码。</div>
              </div>
              <button class="btn primary" onclick="openLessonModal()">+ 记录错题/优解</button>
            </div>
            <div id="lessons-list"></div>
          </div>
        </div>

        <!-- 子视图 3：防背锅变更账本 -->
        <div class="subview" id="sub-audits">
          <div class="card">
            <div class="card-head">
              <div>
                <h3>防背锅变更审计账本（语义自主留痕 + 自动锚定 git commit）</h3>
                <div class="muted">默认由 Agent 结合语义自动记录（如“刚刚又说让改了”、“之前好好的怎么报错了”排查出某人改错）；平时 0 Token 静默。</div>
              </div>
              <button class="btn primary" onclick="openAuditModal()">+ 手动补一条留痕</button>
            </div>
            <div class="row" style="margin-bottom:12px">
              <input type="text" id="audit-q" placeholder="搜索要求方、排查根因、SQL、文件、日期..." style="max-width:360px" onkeydown="if(event.key==='Enter')loadAudits()">
              <button class="btn" onclick="loadAudits()">检索留痕</button>
            </div>
            <div id="audits-list"></div>
          </div>
        </div>

        <!-- 子视图 4：记忆辅助自动化任务（仅 Agent 可新增，页面只允许开关/试跑/删除） -->
        <div class="subview" id="sub-automations">
          <div class="card">
            <div class="card-head">
              <div>
                <h3>⚡ 记忆辅助自动化任务（由 Agent 创建 · 故障自动隔离）</h3>
                <div class="muted">页面仅提供开启/关闭、立即试跑与删除；如需新增（如「明天早上提醒我 xxx」「提交推送完自动打包放桌面」「定时巡检整理记忆」），直接在对话里交代 Agent 即可。</div>
              </div>
              <button class="btn sm" onclick="loadAutomations()">刷新任务</button>
            </div>
            <div id="automations-list"></div>
          </div>
        </div>

        <!-- 子视图 5：队列守护、符号协议与系统控制 -->
        <div class="subview" id="sub-daemon">
          <div class="grid-2">
            <div class="card">
              <div class="card-head">
                <h3>异步队列写入守护（无 MCP · 3 次重试）</h3>
                <div class="row">
                  <button class="btn sm ok" onclick="daemonCtrl('start')">启动</button>
                  <button class="btn sm danger" onclick="daemonCtrl('stop')">停止</button>
                  <button class="btn sm primary" onclick="openQueueInspector()">检视队列/死信</button>
                </div>
              </div>
              <div id="daemon-stats" class="muted" style="margin-bottom:12px"></div>
              <div class="row" style="margin-bottom:12px">
                <button class="btn sm" onclick="daemonCtrl('flush')">主动消费全部待办</button>
                <button class="btn sm" onclick="daemonCtrl('requeue')">重试全部死信</button>
                <button class="btn sm" onclick="daemonCtrl('ack_alerts')">清除告警横幅</button>
              </div>
              <h4 style="margin:12px 0 8px">最近异步写入审计流</h4>
              <div id="write-events-list" style="max-height:260px;overflow:auto"></div>
            </div>

            <div class="card">
              <div class="card-head">
                <h3>Emoji 写入回显协议（支持部分/全量 [...] 兜底）</h3>
                <button class="btn primary" onclick="saveSymbolConfig()">保存符号配置</button>
              </div>
              <div class="field">
                <label>回显模式</label>
                <select id="sym-mode">
                  <option value="default">默认自定义 Emoji（推荐）</option>
                  <option value="partial_fallback">部分降级（仅开启的项改用 [...] 兜底，其余保持 Emoji）</option>
                  <option value="bracket_all">全局切换特殊符号（全部使用 [...] 括起来）</option>
                </select>
              </div>
              <div class="row" style="margin-bottom:12px;gap:18px">
                <label class="sw sm"><input type="checkbox" id="sym-safe-emoji"><span class="sw-track"></span><span>优先使用跨终端高兼容 Emoji（🔄 / 🔥）</span></label>
                <label class="sw sm"><input type="checkbox" id="sym-passive-badge"><span class="sw-track"></span><span>被动写入也显示末尾极简角标</span></label>
              </div>
              <table>
                <thead><tr><th>写入类型</th><th>当前符号</th><th>自定义 Emoji</th><th>单项降级为 [...]</th></tr></thead>
                <tbody id="sym-tbody"></tbody>
              </table>
            </div>
          </div>

          <div class="card">
            <div class="card-head">
              <h3>全局读写门禁与敏感隐私控制</h3>
              <button class="btn primary" onclick="saveGlobalConfig()">保存全局设置</button>
            </div>
            <div class="row" style="gap:22px">
              <label class="sw ok-sw"><input type="checkbox" id="cfg-write-enabled"><span class="sw-track"></span><span>允许写入记忆（关闭即进入只读保护模式）</span></label>
              <label class="sw"><input type="checkbox" id="cfg-read-enabled"><span class="sw-track"></span><span>允许 Hook 自动按需读取召回</span></label>
              <label class="sw danger-sw"><input type="checkbox" id="cfg-sens-write" onchange="onToggleSensitiveWrite(this)"><span class="sw-track"></span><span>🔒 允许记录真实凭据（密码/密钥赋值）</span></label>
              <label class="sw"><input type="checkbox" id="cfg-sens-mask"><span class="sw-track"></span><span>召回敏感信息时自动局部打码</span></label>
            </div>
          </div>
        </div>
      </section>
    </div>
  </main>
</div>

<!-- 📦 异步写入队列与死信检视弹窗 -->
<div class="modal-mask" id="queue-modal">
  <div class="modal wide">
    <div class="card-head">
      <div>
        <h3 style="margin:0">📦 异步写入队列与死信检视器</h3>
        <div class="muted">查看待消费、重试中与失败死信明细；可单条重新发送、主动强制写入或删除。</div>
      </div>
      <div class="row">
        <button class="btn sm ok" onclick="daemonCtrl('flush').then(loadQueueInspector)">立即消费待办</button>
        <button class="btn sm" onclick="loadQueueInspector()">刷新队列</button>
        <button class="btn sm" onclick="closeModal('queue-modal')">关闭</button>
      </div>
    </div>
    <div id="queue-inspector-body"></div>
  </div>
</div>

<!-- 记忆详情与编辑弹窗 -->
<div class="modal-mask" id="mem-detail-modal">
  <div class="modal wide">
    <div class="card-head">
      <h3 id="md-title" style="margin:0">记忆详情</h3>
      <div class="row">
        <button class="btn sm ok" id="md-verify-btn">标为已验证</button>
        <button class="btn sm primary" id="md-edit-btn">编辑正文</button>
        <button class="btn sm danger" id="md-del-btn">移入回收站</button>
        <button class="btn sm" onclick="closeModal('mem-detail-modal')">关闭</button>
      </div>
    </div>
    <div id="md-meta" class="muted" style="margin-bottom:10px"></div>
    <div id="md-content" class="list-item-body" style="background:#0f172e;padding:14px;border-radius:10px;border:1px solid var(--line);max-height:46vh;overflow-y:auto"></div>
    <div id="md-notes"></div>
  </div>
</div>

<!-- 高危倒计时强警告弹窗 -->
<div class="modal-mask" id="danger-modal">
  <div class="modal danger-modal">
    <div class="row" style="align-items:flex-start;flex-wrap:nowrap">
      <div class="danger-icon">!</div>
      <div>
        <h3 id="danger-title" style="margin:0 0 6px;color:var(--danger)">高敏感隐私风险警告</h3>
        <p id="danger-desc" class="muted" style="margin:0;color:#ffd0d7"></p>
      </div>
    </div>
    <div style="margin:16px 0;padding:12px;background:rgba(255,92,114,.1);border-radius:8px">
      <label class="sw danger-sw"><input type="checkbox" id="danger-ack-chk" onchange="updateDangerConfirmBtn()"><span class="sw-track"></span><span>我已充分阅读上述高危风险提示，自愿授权并自行承担一切隐私与数据泄露责任。</span></label>
    </div>
    <div class="row" style="justify-content:flex-end">
      <button class="btn" onclick="cancelDangerModal()">取消</button>
      <button class="btn danger" id="danger-confirm-btn" disabled onclick="confirmDangerModal()">确认开启</button>
    </div>
  </div>
</div>

<!-- 记录歌曲与常用播放器弹窗 -->
<div class="modal-mask" id="music-modal">
  <div class="modal">
    <h3 style="margin-top:0">🎵 记录歌曲与常用播放器偏好</h3>
    <div class="field"><label>歌曲名称（如：晴天 / 夜曲）</label><input type="text" id="mu-title"></div>
    <div class="row">
      <div class="field" style="flex:1"><label>歌手（可选）</label><input type="text" id="mu-artist"></div>
      <div class="field" style="flex:1"><label>常用播放器（如 Apple Music / 网易云 / QQ音乐）</label><input type="text" id="mu-player" placeholder="Apple Music"></div>
    </div>
    <div class="row">
      <div class="field" style="flex:1"><label>播放次数</label><input type="number" id="mu-count" value="1" min="1"></div>
      <div class="field" style="flex:2"><label>场景标签（逗号分隔）</label><input type="text" id="mu-tags" placeholder="写代码, 放松"></div>
    </div>
    <div class="row" style="justify-content:flex-end">
      <button class="btn" onclick="closeModal('music-modal')">取消</button>
      <button class="btn primary" onclick="submitMusic()">记录并同步图谱</button>
    </div>
  </div>
</div>

<!-- 新增/编辑记忆弹窗 -->
<div class="modal-mask" id="mem-modal">
  <div class="modal wide">
    <h3 id="mem-modal-title" style="margin-top:0">新增记忆</h3>
    <input type="hidden" id="m-id">
    <div class="field"><label>标题</label><input type="text" id="m-title"></div>
    <div class="row">
      <div class="field" style="flex:1"><label>分类</label><input type="text" id="m-category" value="general"></div>
      <div class="field" style="flex:1"><label>来源 Agent</label>
        <select id="m-source">
          <option value="manual">手动新增</option><option value="claude">Claude Code</option>
          <option value="codex">Codex</option><option value="antigravity">Antigravity</option><option value="opencode">OpenCode</option>
        </select>
      </div>
    </div>
    <div class="field"><label>标签（逗号分隔）</label><input type="text" id="m-tags"></div>
    <div class="field"><label>关联项目路径（可选，用于目录精准召回）</label><input type="text" id="m-paths"></div>
    <div class="field"><label>记忆正文</label><textarea id="m-content" style="min-height:160px"></textarea></div>
    <div class="row" style="margin-bottom:14px;gap:18px">
      <label class="sw sm"><input type="checkbox" id="m-pinned"><span class="sw-track"></span><span>全局置顶</span></label>
      <label class="sw sm danger-sw"><input type="checkbox" id="m-sensitive"><span class="sw-track"></span><span>🔒 标记为敏感记忆</span></label>
    </div>
    <div class="row" style="justify-content:flex-end">
      <button class="btn" onclick="closeModal('mem-modal')">取消</button>
      <button class="btn primary" onclick="submitMemory()">保存</button>
    </div>
  </div>
</div>

<!-- 新增图谱节点弹窗 -->
<div class="modal-mask" id="node-modal">
  <div class="modal">
    <h3 style="margin-top:0">新增人物肖像拓扑节点</h3>
    <div class="field"><label>节点名称（如：朋友、朋友1、搞笑图片、玩游戏）</label><input type="text" id="n-label"></div>
    <div class="row">
      <div class="field" style="flex:1"><label>节点类型（仅限与人相关）</label>
        <select id="n-kind">
          <option value="group">关系分组 (朋友/家人/同事)</option>
          <option value="person" selected>具体人物 (如朋友1/兄弟)</option>
          <option value="interaction">人物互动/事件 (如发搞笑图片/喊玩游戏)</option>
          <option value="interest">兴趣娱乐 (如游戏/电影)</option>
          <option value="music">听歌喜好</option>
          <option value="health">健康关注</option>
          <option value="habit">作息习惯</option>
          <option value="preference">个人偏好</option>
          <option value="secret">🔒 L2 高敏个人资料</option>
        </select>
      </div>
      <div class="field" style="flex:1"><label>隐私级别</label>
        <select id="n-level"><option value="L0">L0 通用</option><option value="L1" selected>L1 个人肖像</option><option value="L2">L2 高敏</option></select>
      </div>
    </div>
    <div class="field"><label>挂载到上级节点（可多跳，例如挂到「朋友」或「朋友1」下）</label><select id="n-link-to"></select></div>
    <div class="field"><label>关系名称（如：朋友、发来、一起玩、喜欢）</label><input type="text" id="n-relation" value="关联"></div>
    <div class="field"><label>详情摘要</label><textarea id="n-summary"></textarea></div>
    <div class="row" style="justify-content:flex-end">
      <button class="btn" onclick="closeModal('node-modal')">取消</button>
      <button class="btn primary" onclick="submitNode()">添加到拓扑图</button>
    </div>
  </div>
</div>

<!-- 连接任意两个已有节点弹窗（横向互连，如朋友1 <-> 朋友2 互相认识） -->
<div class="modal-mask" id="edge-modal">
  <div class="modal">
    <h3 style="margin-top:0">🔗 建立任意两节点间的拓扑关联</h3>
    <div class="muted" style="margin-bottom:12px">用于连接不同分支上的节点（例如：朋友1 与 朋友2 互相认识，或 朋友1 关联 玩游戏）。</div>
    <div class="row">
      <div class="field" style="flex:1"><label>源节点</label><select id="e-src"></select></div>
      <div class="field" style="flex:1"><label>目标节点</label><select id="e-dst"></select></div>
    </div>
    <div class="field"><label>关系名称（如：互相认识、一起玩、同一群聊）</label><input type="text" id="e-rel" value="互相认识"></div>
    <div class="row" style="justify-content:flex-end">
      <button class="btn" onclick="closeModal('edge-modal')">取消</button>
      <button class="btn primary" onclick="submitEdge()">建立连接</button>
    </div>
  </div>
</div>

<!-- 错题本弹窗 -->
<div class="modal-mask" id="lesson-modal">
  <div class="modal">
    <h3 style="margin-top:0">记录代码错题与已验证优解</h3>
    <div class="field"><label>标题</label><input type="text" id="l-title"></div>
    <div class="field"><label>项目路径（可选）</label><input type="text" id="l-proj"></div>
    <div class="field"><label>踩坑特征 / 报错信息</label><textarea id="l-symptom"></textarea></div>
    <div class="field"><label>错误写法（避坑）</label><textarea id="l-bad"></textarea></div>
    <div class="field"><label>已验证更优解法</label><textarea id="l-good"></textarea></div>
    <div style="margin-bottom:14px">
      <label class="sw ok-sw"><input type="checkbox" id="l-verified" checked><span class="sw-track"></span><span>已实测验证（开启后才会高权自动注入给 Agent）</span></label>
    </div>
    <div class="row" style="justify-content:flex-end">
      <button class="btn" onclick="closeModal('lesson-modal')">取消</button>
      <button class="btn primary" onclick="submitLesson()">保存错题</button>
    </div>
  </div>
</div>

<!-- 防背锅留痕弹窗 -->
<div class="modal-mask" id="audit-modal">
  <div class="modal">
    <h3 style="margin-top:0">补充防背锅变更留痕</h3>
    <div class="row">
      <div class="field" style="flex:1"><label>要求方/责任人（如：运维、业务方、某人误改）</label><input type="text" id="a-req" value="运维"></div>
      <div class="field" style="flex:1"><label>项目目录（自动采集 git commit）</label><input type="text" id="a-proj"></div>
    </div>
    <div class="field"><label>变更或报错根因摘要</label><textarea id="a-sum"></textarea></div>
    <div class="field"><label>涉及 SQL / 关键代码产物（可选）</label><textarea id="a-sql"></textarea></div>
    <div class="field"><label>截图路径或参考说明（可选）</label><input type="text" id="a-shot"></div>
    <div class="row" style="justify-content:flex-end">
      <button class="btn" onclick="closeModal('audit-modal')">取消</button>
      <button class="btn primary" onclick="submitAudit()">保存留痕</button>
    </div>
  </div>
</div>

<!-- ⚙️ 首次安装向导 / 右上角齿轮（重装 · 删除 · Agent 管理）弹窗 -->
<div class="modal-mask" id="setup-modal">
  <div class="modal wide">
    <div class="card-head">
      <div>
        <h3 id="setup-modal-title" style="margin:0">⚙️ 系统安装、重装与卸载管理</h3>
        <div id="setup-modal-sub" class="muted">勾选要接入的 Agent 宿主，一键安装或无损重装；也可在此停写或彻底卸载。</div>
      </div>
      <button class="btn sm" id="setup-close-btn" onclick="closeModal('setup-modal')">关闭</button>
    </div>

    <div id="setup-wizard-steps" class="row" style="margin-bottom:14px;display:none">
      <span class="badge ok" id="wiz-s1">① 选择接入 Agent</span>
      <span class="muted">→</span>
      <span class="badge" id="wiz-s2">② 注册 Hook &amp; 启动守护</span>
      <span class="muted">→</span>
      <span class="badge" id="wiz-s3">③ 完成进入工作台</span>
    </div>

    <div class="sec-label">选择要接入的 Agent 宿主（自动探测本机已安装项）</div>
    <div id="setup-hosts-grid" class="grid-2" style="margin-bottom:14px"></div>
    <div class="row" style="justify-content:space-between;margin-bottom:14px">
      <label class="sw sm ok-sw"><input type="checkbox" id="setup-start-daemon" checked><span class="sw-track"></span><span>安装后自动启动轻量异步写入队列守护</span></label>
      <button class="btn primary" id="setup-install-btn" onclick="runWebSetup()">一键安装 / 无损重装</button>
    </div>
    <div id="setup-result-box" class="note-box" style="display:none;border-color:var(--accent2);background:rgba(56,211,159,.1)"></div>

    <div id="setup-hooks-zone" style="margin-top:16px">
      <div class="sec-label">🔧 Hook 体检、一键修复、强制重写与删除触发（绝不误伤第三方 Hook）</div>
      <div class="row" style="justify-content:space-between;margin-bottom:10px">
        <span class="muted">自动检测 JSON 损坏、重复注册、脚本路径失效与事件缺失；删除触发不删本地记忆。</span>
        <div class="row">
          <button class="btn sm" onclick="refreshHookDiagnostics(true)">实测体检</button>
          <button class="btn sm ok" onclick="runHookAction('repair')">全部一键修复</button>
          <button class="btn sm primary" onclick="runHookAction('rewrite')">全部重写</button>
          <button class="btn sm danger" onclick="runHookAction('delete')">全部删触发</button>
        </div>
      </div>
      <div id="hook-diag-list"></div>
    </div>

    <div id="setup-danger-zone" style="margin-top:16px">
      <div class="sec-label" style="color:#ff9ba8">停用、移除与彻底删除</div>
      <div class="list-item">
        <div class="list-item-head">
          <div>
            <strong>暂停写入（只读模式）</strong>
            <div class="muted">停用队列守护与写入 Hook，保留所有历史记忆与读取能力。</div>
          </div>
          <button class="btn sm" onclick="runWebUninstall('pause_write', true)">暂停写入</button>
        </div>
      </div>
      <div class="list-item">
        <div class="list-item-head">
          <div>
            <strong>移除外装（保留读取与本地数据）</strong>
            <div class="muted">停止写入并解除安装清单，历史记忆文件完好留在本地。</div>
          </div>
          <div class="row">
            <button class="btn sm" onclick="runWebUninstall('remove', true)">移除但保留读取</button>
            <button class="btn sm" onclick="runWebUninstall('remove', false)">清 Hook 仅留文件</button>
          </div>
        </div>
      </div>
      <div class="list-item" style="border-color:rgba(255,92,114,.45)">
        <div class="list-item-head">
          <div>
            <strong style="color:var(--danger)">彻底根除（不可恢复）</strong>
            <div class="muted">停止守护、清理全部 Hook 与规则块，并永久删除本地记忆数据目录。</div>
          </div>
          <button class="btn sm danger" onclick="confirmWebPurgeAll()">彻底根除</button>
        </div>
      </div>
    </div>
  </div>
</div>

<!-- 回收站弹窗 -->
<div class="modal-mask" id="trash-modal">
  <div class="modal wide">
    <div class="card-head">
      <h3 style="margin:0">回收站</h3>
      <button class="btn sm danger" onclick="purgeAllTrash()">清空全部</button>
    </div>
    <div id="trash-list" style="max-height:360px;overflow:auto"></div>
    <div class="row" style="justify-content:flex-end;margin-top:12px">
      <button class="btn" onclick="closeModal('trash-modal')">关闭</button>
    </div>
  </div>
</div>

<div class="toast" id="toast"></div>

<script>
let SNAP = {snap_json};
let MEM_CACHE = {{}};
let graphCoords = {{}};
let dangerCallback = null;
let dangerCancelCb = null;
let dangerTimer = null;
let dangerLeft = 0;
let draggingNid = null;

const KIND_COLORS = {{
  user:'#5b8cff', group:'#a57bff', person:'#38d39f', interaction:'#39c6e8',
  interest:'#ff6ec7', music:'#ff6ec7', health:'#ff5c72', habit:'#f5b74f',
  preference:'#39c6e8', secret:'#ff4260'
}};

function $(s){{return document.querySelector(s)}}
function esc(v){{return String(v??'').replace(/[&<>"']/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c]))}}
function toast(msg){{const t=$('#toast');t.textContent=msg;t.classList.add('show');setTimeout(()=>t.classList.remove('show'),2600)}}

async function api(url, opts={{}}){{
  const r = await fetch(url, {{headers:{{'Content-Type':'application/json'}}, ...opts}});
  const d = await r.json();
  if(!r.ok) throw new Error(d.error || '请求失败');
  return d;
}}

function openModal(id){{$('#'+id).classList.add('show')}}
function closeModal(id){{$('#'+id).classList.remove('show')}}
function anyModalOpen(){{return !!document.querySelector('.modal-mask.show')}}

function askDangerConfirm({{title, desc, seconds, onConfirm, onCancel}}){{
  dangerCallback = onConfirm;
  dangerCancelCb = onCancel;
  dangerLeft = Math.max(3, seconds || 5);
  $('#danger-title').textContent = title;
  $('#danger-desc').textContent = desc;
  $('#danger-ack-chk').checked = false;
  clearInterval(dangerTimer);
  updateDangerConfirmBtn();
  openModal('danger-modal');
  dangerTimer = setInterval(()=>{{
    dangerLeft = Math.max(0, dangerLeft - 1);
    updateDangerConfirmBtn();
    if(dangerLeft <= 0) clearInterval(dangerTimer);
  }}, 1000);
}}

function updateDangerConfirmBtn(){{
  const btn = $('#danger-confirm-btn');
  const ack = $('#danger-ack-chk').checked;
  if(dangerLeft > 0){{
    btn.disabled = true;
    btn.textContent = `请认真阅读风险提示 (${{dangerLeft}}s)`;
  }}else{{
    btn.disabled = !ack;
    btn.textContent = '我已确认风险，继续开启';
  }}
}}

function cancelDangerModal(){{
  clearInterval(dangerTimer);
  closeModal('danger-modal');
  if(dangerCancelCb) dangerCancelCb();
}}

function confirmDangerModal(){{
  clearInterval(dangerTimer);
  closeModal('danger-modal');
  if(dangerCallback) dangerCallback();
}}

function switchMain(name){{
  document.querySelectorAll('.nav-btn').forEach(b=>b.classList.toggle('active', b.dataset.nav===name));
  document.querySelectorAll('.view').forEach(v=>v.classList.toggle('active', v.id==='view-'+name));
  $('#page-title').textContent = name==='portrait' ? '人物肖像与神经网图谱' : '全局记忆与多 Agent 协同中心';
  if(name==='memory'){{loadMemories();loadLessons();loadAudits();loadAutomations();loadDaemonPanel();}}
}}

function switchSub(name){{
  document.querySelectorAll('.subtab').forEach(b=>b.classList.toggle('active', b.dataset.sub===name));
  document.querySelectorAll('.subview').forEach(v=>v.classList.toggle('active', v.id==='sub-'+name));
  if(name==='items') loadMemories();
  if(name==='lessons') loadLessons();
  if(name==='audits') loadAudits();
  if(name==='automations') loadAutomations();
  if(name==='daemon') loadDaemonPanel();
}}

function copyStoragePath(){{
  const dir = (SNAP.config && SNAP.config.storage_dir) || '';
  if(navigator.clipboard && dir){{ navigator.clipboard.writeText(dir); toast('已复制存储路径：'+dir); }}
}}

function renderTopStatus(){{
  const cfg = SNAP.config || {{}};
  const por = SNAP.portrait || {{}};
  const d = SNAP.daemon || {{}};
  const qc = d.queue_counts || {{}};
  $('#nav-nodes-badge').textContent = (SNAP.counts && SNAP.counts.nodes) || 0;
  $('#nav-mem-badge').textContent = (SNAP.counts && SNAP.counts.memories) || 0;
  $('#trash-cnt').textContent = (SNAP.counts && SNAP.counts.trash) || 0;
  $('#auto-tab-cnt').textContent = (SNAP.counts && SNAP.counts.automations) || 0;

  $('#write-dot').className = 'dot' + (cfg.write_enabled ? '' : ' off');
  $('#write-pill-txt').textContent = cfg.write_enabled ? '写入正常' : '只读模式';
  $('#portrait-dot').className = 'dot' + (por.portrait_enabled ? '' : ' off');
  $('#portrait-pill-txt').textContent = por.portrait_enabled ? '肖像开启' : '肖像关闭';

  // 右上角守护与队列胶囊（有死信时红色高亮，点击直接打开队列检视器）
  const deadCnt = qc.failed || 0;
  const dPill = $('#top-daemon-pill');
  dPill.className = 'pill clickable' + (deadCnt > 0 ? ' has-dead' : '');
  $('#daemon-dot').className = 'dot' + (d.running ? '' : ' off');
  $('#top-daemon-txt').textContent = `${{d.running ? '守护 PID '+d.pid : '守护已停'}} · 待:${{qc.inbox||0}} 重试:${{qc.retry||0}} 死信:${{deadCnt}}`;

  const pPill = $('#top-path-pill');
  pPill.textContent = '📁 ' + (cfg.storage_dir || '');
  pPill.title = '存储路径（点击复制）：' + (cfg.storage_dir || '');

  const alerts = d.active_alerts || [];
  const bar = $('#global-alert-bar');
  if(alerts.length || deadCnt > 0){{
    bar.classList.add('show');
    bar.innerHTML = `<div class="row" style="justify-content:space-between">
      <div><strong>🚨 队列中存在 ${{deadCnt}} 条死信任务（${{alerts.length}} 条未确认告警）</strong>
      ${{alerts.slice(0,2).map(a=>`<div style="margin-top:3px;font-size:12px">• [${{esc(a.source_agent)}}] ${{esc(a.title)}} — ${{esc(a.error)}}</div>`).join('')}}
      </div>
      <div class="row"><button class="btn sm primary" onclick="openQueueInspector()">打开队列查看并重发/强制写入</button></div>
    </div>`;
  }}else{{
    bar.classList.remove('show');
  }}
}}

// ===================== 右上角队列与死信检视弹窗 =====================
async function openQueueInspector(){{
  openModal('queue-modal');
  await loadQueueInspector();
}}

async function loadQueueInspector(){{
  const res = await api('/api/queue/inspect');
  const q = res.queues || {{}};
  const sections = [
    {{key:'failed', label:'🚨 死信队列（重试超 3 次失败）', badge:'danger'}},
    {{key:'retry', label:'🔄 重试中队列', badge:'warn'}},
    {{key:'inbox', label:'📥 待消费队列', badge:'ok'}},
    {{key:'emergency', label:'🛟 应急兜底目录', badge:'purple'}}
  ];
  let html = '';
  let total = 0;
  sections.forEach(sec=>{{
    const rows = q[sec.key] || [];
    total += rows.length;
    if(!rows.length) return;
    html += `<div class="sec-label">${{sec.label}} (${{rows.length}})</div>`;
    html += rows.map(r=>`
      <div class="list-item">
        <div class="list-item-head">
          <div>
            <strong>${{esc(r.title)}}</strong>
            <span class="badge">${{esc(r.source_agent)}}</span>
            <span class="badge ${{sec.badge}}">${{esc(r.kind)}} · 重试 ${{r.attempts}}/${{r.max_retries}}</span>
          </div>
          <div class="row">
            <button class="btn sm ok" onclick="forceWriteTask('${{esc(r.task_id)}}', false)">主动写入</button>
            <button class="btn sm primary" onclick="forceWriteTask('${{esc(r.task_id)}}', true)" title="忽略敏感拦截强制落盘">强制写入(含敏感)</button>
            <button class="btn sm" onclick="requeueOneTask('${{esc(r.task_id)}}')">重新入队</button>
            <button class="btn sm danger" onclick="deleteQueueTask('${{esc(r.task_id)}}')">删除</button>
          </div>
        </div>
        ${{r.last_error ? `<div class="note-box" style="border-color:var(--danger);background:rgba(255,92,114,.1)">失败原因：${{esc(r.last_error)}}</div>` : ''}}
        <div class="list-item-body" style="max-height:110px;overflow:auto;font-size:12px">${{esc(r.content_preview)}}</div>
        <div class="muted">Task ID: ${{esc(r.task_id)}} · 创建: ${{esc(r.created_at)}}</div>
      </div>`).join('');
  }});
  if(!total){{
    html = '<div class="list-item muted" style="text-align:center;padding:28px">✅ 当前所有队列（待消费 / 重试 / 死信 / 应急）均已清空，写入健康！</div>';
  }}
  $('#queue-inspector-body').innerHTML = html;
}}

async function requeueOneTask(tid){{
  try{{
    await api('/api/queue/requeue-one', {{method:'POST', body:JSON.stringify({{task_id:tid}})}});
    toast('已重新放入待消费队列');
    await loadQueueInspector(); await refreshAll();
  }}catch(e){{ toast('操作失败：'+e.message); }}
}}

async function forceWriteTask(tid, allowSens){{
  try{{
    await api('/api/queue/force-write', {{method:'POST', body:JSON.stringify({{task_id:tid, allow_sensitive:allowSens}})}});
    toast('⚡ 已主动完成写入并同步图谱');
    await loadQueueInspector(); await refreshAll(); loadMemories();
  }}catch(e){{ toast('主动写入失败：'+e.message); }}
}}

async function deleteQueueTask(tid){{
  await api('/api/queue/delete', {{method:'POST', body:JSON.stringify({{task_id:tid}})}});
  toast('已删除该队列任务');
  await loadQueueInspector(); await refreshAll();
}}

// ===================== 肖像、喜好与图谱 =====================
function renderMusicList(){{
  const players = (SNAP.portrait && SNAP.portrait.preferred_players) || [];
  $('#players-bar').innerHTML = players.length
    ? '<span class="muted">常用播放器：</span>' + players.map(p=>`<span class="badge purple">🎧 ${{esc(p.name)}} (${{p.count}}次)</span>`).join('')
    : '<span class="muted">常用播放器：暂未捕获（后台低权重自动记录）</span>';

  const tracks = (SNAP.portrait && SNAP.portrait.music_preferences) || [];
  const box = $('#music-list');
  if(!tracks.length){{
    box.innerHTML = '<div class="muted">暂未记录歌曲喜好。日常对话提及会在后台低权重自动沉淀，绝不干扰主任务。</div>';
    return;
  }}
  box.innerHTML = tracks.map(t=>`
    <div class="list-item" style="min-width:225px;flex:1;margin-bottom:0">
      <div class="list-item-head">
        <div>
          <div class="list-item-title">🎵 ${{esc(t.title)}}</div>
          <div class="muted">${{esc(t.artist || '未知歌手')}}${{t.player?' · '+esc(t.player):''}}</div>
        </div>
        <span class="badge pink">${{t.play_count||1}} 次</span>
      </div>
      <div class="row" style="justify-content:space-between;margin-top:8px">
        <button class="btn sm ok" onclick="bumpMusic('${{esc(t.title)}}')">+1 播放</button>
        <button class="btn sm danger" onclick="deleteMusic('${{esc(t.id)}}')">移除</button>
      </div>
    </div>`).join('');
}}

function renderCollectorCards(list, isHighSensitive){{
  return list.map(c=>{{
    const armedCls = c.enabled ? (isHighSensitive ? ' armed' : ' steward-armed') : '';
    const badgeCls = c.enabled ? (isHighSensitive ? 'danger' : 'ok') : (isHighSensitive ? 'warn' : '');
    const swCls = isHighSensitive ? 'sw sm danger-sw' : 'sw sm ok-sw';
    return `<div class="collector-card${{armedCls}}">
      <div>
        <div class="list-item-head" style="margin-bottom:6px">
          <div class="list-item-title">${{esc(c.label)}}</div>
          <span class="badge ${{badgeCls}}">${{c.enabled ? '已授权开启' : esc(c.risk_label || '默认关闭')}}</span>
        </div>
        <div class="muted">${{esc(c.disclaimer)}}</div>
      </div>
      <div class="row" style="justify-content:space-between;padding-top:6px;border-top:1px solid var(--line)">
        <span class="muted">隔离进程 · 倒计时 ${{c.countdown_sec}}s</span>
        <label class="${{swCls}}"><input type="checkbox" ${{c.enabled?'checked':''}} onchange="onToggleCollector(this,'${{esc(c.id)}}')"><span class="sw-track"></span><span>${{c.enabled?'已开启':'未开启'}}</span></label>
      </div>
    </div>`;
  }}).join('');
}}

function renderPortrait(){{
  const p = SNAP.portrait || {{}};
  $('#chk-portrait-enabled').checked = !!p.portrait_enabled;
  $('#chk-silent-health').checked = !!p.silent_health_capture;
  $('#chk-auto-care').checked = p.autonomous_care_enabled !== undefined ? !!p.autonomous_care_enabled : !!p.late_night_care_enabled;
  $('#chk-l2-portrait').checked = !!p.allow_l2_sensitive_portrait;
  const id = p.identity || {{}};
  const hp = p.health_profile || {{}};
  $('#p-nickname').value = id.nickname || '';
  $('#p-role').value = id.role || '';
  $('#p-style').value = id.communication_style || '';
  $('#p-rules').value = id.work_rules || '';
  $('#p-care-style').value = p.care_style || 'gentle_brief';
  $('#p-care-guide').value = hp.care_guidelines || '';

  renderMusicList();

  const acl = p.agent_acl || {{}};
  $('#acl-tbody').innerHTML = Object.keys(acl).map(aid=>{{
    const a = acl[aid];
    return `<tr data-acl-agent="${{esc(aid)}}">
      <td><strong>${{esc(aid)}}</strong></td>
      <td><label class="sw sm ok-sw"><input type="checkbox" class="acl-en" ${{a.enabled?'checked':''}}><span class="sw-track"></span></label></td>
      <td><select class="acl-lvl" style="max-width:142px">
        <option value="L0" ${{a.max_level==='L0'?'selected':''}}>L0 基础偏好</option>
        <option value="L1" ${{a.max_level==='L1'?'selected':''}}>L1 生活与健康</option>
        <option value="L2" ${{a.max_level==='L2'?'selected':''}}>L2 高敏全开</option>
      </select></td>
      <td><label class="sw sm"><input type="checkbox" class="acl-care" ${{a.allow_health_care?'checked':''}}><span class="sw-track"></span></label></td>
      <td><label class="sw sm"><input type="checkbox" class="acl-silent" ${{a.silent_background_capture?'checked':''}}><span class="sw-track"></span></label></td>
      <td><label class="sw sm danger-sw"><input type="checkbox" class="acl-l2" ${{a.allow_l2_secrets?'checked':''}} onchange="onToggleAgentL2(this,'${{esc(aid)}}')"><span class="sw-track"></span></label></td>
    </tr>`;
  }}).join('');

  const cols = Object.values(p.collectors || {{}});
  $('#collectors-steward').innerHTML = renderCollectorCards(cols.filter(c=>c.group==='steward'), false);
  $('#collectors-sensitive').innerHTML = renderCollectorCards(cols.filter(c=>c.group!=='steward'), true);
  renderCollectorStatus();

  renderGraph();
}}

function renderCollectorStatus(){{
  const el = $('#collector-live-status');
  if(!el) return;
  const col = SNAP.collector || {{}};
  const tel = col.telemetry || {{}};
  const runTxt = col.running ? `🟢 独立采集器运行中 (PID ${{col.pid}} · ${{esc(col.platform||'')}})` : `🔴 独立采集器未运行 (${{esc(col.platform||'')}})`;
  const parts = [];
  if(tel.active_app) parts.push(`前台:${{esc(tel.active_app)}}`);
  if(tel.continuous_active_minutes) parts.push(`连续活跃:${{Math.round(tel.continuous_active_minutes)}}分钟`);
  if(tel.current_track && tel.current_track.title) parts.push(`正在听:《${{esc(tel.current_track.title)}}》`);
  if(tel.top_domains && tel.top_domains.length) parts.push(`常访:${{tel.top_domains.slice(0,3).map(d=>esc(d.domain)).join(',')}}`);
  if(tel.recent_clipboard && tel.recent_clipboard.length) parts.push(`剪贴板线索:${{tel.recent_clipboard.length}}条`);
  el.innerHTML = `${{runTxt}}${{parts.length ? ' · ' + parts.join(' · ') : ' · 暂未采集到新遥测（点击「立即采一次」可马上测试）'}}`;
}}

async function collectorCtrl(action){{
  try{{
    const res = await api('/api/collector/control', {{method:'POST', body:JSON.stringify({{action}})}});
    SNAP.collector = res.collector;
    renderCollectorStatus();
    toast('跨平台采集器指令已执行：' + action);
  }}catch(e){{ toast('操作失败：'+e.message); }}
}}

function computeTopologyLayout(nodes, edges){{
  const W = 700, H = 430, cx = W/2, cy = H/2;
  // 1. BFS 计算每个节点到中心用户节点的最短跳数（支持多跳关系拓扑）
  const adj = {{}};
  nodes.forEach(n=>{{ adj[n.id] = []; }});
  edges.forEach(e=>{{
    if(adj[e.source]) adj[e.source].push(e.target);
    if(adj[e.target]) adj[e.target].push(e.source);
  }});
  const depth = {{ node_user_self: 0 }};
  const parentOf = {{}};
  const q = ['node_user_self'];
  while(q.length){{
    const cur = q.shift();
    for(const nb of (adj[cur] || [])){{
      if(depth[nb] === undefined){{
        depth[nb] = depth[cur] + 1;
        parentOf[nb] = cur;
        q.push(nb);
      }}
    }}
  }}
  const byDepth = {{}};
  nodes.forEach(n=>{{
    const d = depth[n.id] !== undefined ? depth[n.id] : 1;
    (byDepth[d] = byDepth[d] || []).push(n);
  }});
  // 2. 按跳数初始化多环位置（子节点尽量落在父节点外侧扇区）
  if(!graphCoords['node_user_self']) graphCoords['node_user_self'] = {{x:cx, y:cy}};
  Object.keys(byDepth).sort((a,b)=>Number(a)-Number(b)).forEach(dStr=>{{
    const d = Number(dStr);
    if(d === 0) return;
    const grp = byDepth[d];
    grp.forEach((n, idx)=>{{
      if(graphCoords[n.id]) return;
      const pid = parentOf[n.id];
      const pPt = pid && graphCoords[pid];
      if(d === 1 || !pPt){{
        const ang = (2 * Math.PI * idx) / Math.max(1, grp.length) - Math.PI/4;
        graphCoords[n.id] = {{ x: cx + Math.cos(ang)*120, y: cy + Math.sin(ang)*95 }};
      }}else{{
        const siblings = grp.filter(x=>parentOf[x.id]===pid);
        const sIdx = siblings.findIndex(x=>x.id===n.id);
        const baseAng = Math.atan2(pPt.y - cy, pPt.x - cx);
        const spread = 0.72;
        const offset = siblings.length > 1 ? (sIdx - (siblings.length - 1)/2) * spread : 0;
        const ang = baseAng + offset;
        const step = d === 2 ? 96 : 82;
        graphCoords[n.id] = {{
          x: Math.max(46, Math.min(654, pPt.x + Math.cos(ang)*step)),
          y: Math.max(36, Math.min(390, pPt.y + Math.sin(ang)*step*0.86))
        }};
      }}
    }});
  }});
}}

function renderGraph(){{
  const g = SNAP.graph || {{nodes:[], edges:[]}};
  const svg = $('#neural-svg');
  const nodes = g.nodes || [];
  const edges = g.edges || [];
  computeTopologyLayout(nodes, edges);

  let edgeSvg = edges.map(e=>{{
    const a = graphCoords[e.source], b = graphCoords[e.target];
    if(!a || !b) return '';
    const isCross = e.source !== 'node_user_self' && e.target !== 'node_user_self';
    const mx = (a.x+b.x)/2, my = (a.y+b.y)/2;
    const stroke = isCross ? '#38d39f' : '#3d589e';
    const dash = isCross ? ' stroke-dasharray="4 3"' : '';
    return `<g>
      <line x1="${{a.x}}" y1="${{a.y}}" x2="${{b.x}}" y2="${{b.y}}" stroke="${{stroke}}" stroke-width="${{Math.min(3.5, 1.2+(e.weight||1)*0.3)}}" stroke-opacity="0.72"${{dash}}/>
      <text x="${{mx}}" y="${{my-4}}" fill="${{isCross?'#7ee8c4':'#8ea3d9'}}" font-size="10" text-anchor="middle">${{esc(e.relation)}}</text>
    </g>`;
  }}).join('');

  let nodeSvg = nodes.map(n=>{{
    const pt = graphCoords[n.id];
    const col = KIND_COLORS[n.kind] || '#39c6e8';
    const r = n.id==='node_user_self' ? 23 : (n.kind==='group' ? 18 : Math.min(16, 11 + (n.weight||1)*0.45));
    return `<g class="g-node" data-nid="${{esc(n.id)}}" style="cursor:grab" onmousedown="startDragNode(event,'${{esc(n.id)}}')" onclick="inspectNode('${{esc(n.id)}}')">
      <circle cx="${{pt.x}}" cy="${{pt.y}}" r="${{r}}" fill="${{col}}" fill-opacity="0.24" stroke="${{col}}" stroke-width="2"/>
      <text x="${{pt.x}}" y="${{pt.y+r+13}}" fill="#e9eefc" font-size="11" text-anchor="middle">${{esc(n.label)}}</text>
    </g>`;
  }}).join('');
  svg.innerHTML = edgeSvg + nodeSvg;
}}

function startDragNode(ev, nid){{ draggingNid = nid; ev.stopPropagation(); }}
window.addEventListener('mousemove', ev=>{{
  if(!draggingNid) return;
  const svg = $('#neural-svg');
  const rect = svg.getBoundingClientRect();
  const x = Math.max(24, Math.min(676, (ev.clientX - rect.left) * (700 / rect.width)));
  const y = Math.max(24, Math.min(406, (ev.clientY - rect.top) * (430 / rect.height)));
  graphCoords[draggingNid] = {{x, y}};
  renderGraph();
}});
window.addEventListener('mouseup', ()=>{{ draggingNid = null; }});

function inspectNode(nid){{
  const n = (SNAP.graph.nodes||[]).find(x=>x.id===nid);
  if(!n) return;
  const box = $('#node-inspector');
  box.style.display = 'block';
  const delBtn = nid==='node_user_self' ? '' : `<button class="btn sm danger" onclick="deleteNode('${{esc(nid)}}')">删除节点</button>`;
  box.innerHTML = `<div class="list-item-head">
    <div><strong>${{esc(n.label)}}</strong> <span class="badge">${{esc(n.kind)}} · ${{esc(n.level)}}</span> <span class="muted">权重 ${{n.weight}}</span></div>
    ${{delBtn}}
  </div><div class="list-item-body">${{esc(n.summary || '暂无详细说明')}}</div>`;
}}

function openEdgeModal(){{
  const opts = (SNAP.graph.nodes||[]).map(n=>`<option value="${{esc(n.id)}}">${{esc(n.label)}} (${{esc(n.kind)}})</option>`).join('');
  $('#e-src').innerHTML = opts;
  $('#e-dst').innerHTML = opts;
  $('#e-rel').value = '互相认识';
  openModal('edge-modal');
}}

async function submitEdge(){{
  try{{
    const src = $('#e-src').value, dst = $('#e-dst').value, rel = $('#e-rel').value;
    if(src === dst) throw new Error('源节点和目标节点不能相同');
    const r = await api('/api/graph/edge', {{method:'POST', body:JSON.stringify({{source:src, target:dst, relation:rel}})}});
    SNAP.graph = r.graph;
    closeModal('edge-modal');
    renderGraph();
    toast('🔗 已建立跨节点拓扑连接');
  }}catch(e){{ toast('连接失败：'+e.message); }}
}}

async function deleteNode(nid){{
  if(!confirm('确定删除该图谱节点及其关联边吗？')) return;
  const r = await api('/api/graph/delete-node', {{method:'POST', body:JSON.stringify({{id:nid}})}});
  SNAP.graph = r.graph;
  $('#node-inspector').style.display='none';
  renderGraph();
  toast('节点已删除');
}}

function openNodeModal(){{
  const sel = $('#n-link-to');
  sel.innerHTML = (SNAP.graph.nodes||[]).map(n=>`<option value="${{esc(n.id)}}">${{esc(n.label)}} (${{esc(n.kind)}})</option>`).join('');
  $('#n-label').value=''; $('#n-summary').value='';
  openModal('node-modal');
}}

async function submitNode(){{
  try{{
    const r = await api('/api/graph/node', {{method:'POST', body:JSON.stringify({{
      label:$('#n-label').value, kind:$('#n-kind').value, level:$('#n-level').value,
      link_to:$('#n-link-to').value, relation:$('#n-relation').value, summary:$('#n-summary').value
    }})}});
    SNAP.graph = r.graph;
    closeModal('node-modal');
    renderGraph();
    toast('✨ 节点与关联已加入神经网图谱');
  }}catch(e){{ toast('失败：'+e.message); }}
}}

function openMusicModal(){{
  $('#mu-title').value=''; $('#mu-artist').value=''; $('#mu-player').value=''; $('#mu-count').value='1'; $('#mu-tags').value='';
  openModal('music-modal');
}}

async function submitMusic(){{
  try{{
    const r = await api('/api/portrait/music', {{method:'POST', body:JSON.stringify({{
      title:$('#mu-title').value, artist:$('#mu-artist').value, player:$('#mu-player').value,
      increment:Number($('#mu-count').value||1), mood_tags:$('#mu-tags').value
    }})}});
    SNAP.portrait = r.portrait; SNAP.graph = r.graph;
    closeModal('music-modal');
    renderPortrait();
    toast('🎵 已记录歌曲与播放器偏好');
  }}catch(e){{ toast('记录失败：'+e.message); }}
}}

async function bumpMusic(title){{
  const r = await api('/api/portrait/music', {{method:'POST', body:JSON.stringify({{title, increment:1}})}});
  SNAP.portrait = r.portrait; SNAP.graph = r.graph;
  renderPortrait();
  toast(`🎵 《${{title}}》播放次数 +1`);
}}

async function deleteMusic(id){{
  const r = await api('/api/portrait/music/delete', {{method:'POST', body:JSON.stringify({{id}})}});
  SNAP.portrait = r.portrait;
  renderMusicList();
  toast('已移除该歌曲记录');
}}

async function savePortraitQuick(){{
  const r = await api('/api/portrait', {{method:'POST', body:JSON.stringify({{
    portrait_enabled: $('#chk-portrait-enabled').checked,
    silent_health_capture: $('#chk-silent-health').checked,
    autonomous_care_enabled: $('#chk-auto-care').checked
  }})}});
  SNAP.portrait = r.portrait;
  renderTopStatus();
  toast('肖像开关已更新');
}}

function onToggleL2Portrait(el){{
  if(!el.checked){{
    api('/api/portrait', {{method:'POST', body:JSON.stringify({{allow_l2_sensitive_portrait:false}})}}).then(r=>{{SNAP.portrait=r.portrait;toast('已关闭 L2 高敏肖像');}});
    return;
  }}
  el.checked = false;
  askDangerConfirm({{
    title: '🔒 开启 L2 高敏人物肖像风险警告',
    desc: 'L2 级别可能记录账号、登录凭据、证件或极私密信息。一旦授权给远端或中转 Agent，可能存在凭据外泄风险。请确认您完全理解并自行承担全部风险。',
    seconds: 8,
    onConfirm: async ()=>{{
      const r = await api('/api/portrait', {{method:'POST', body:JSON.stringify({{allow_l2_sensitive_portrait:true, l2_disclaimer_accepted_at:new Date().toISOString()}})}});
      SNAP.portrait = r.portrait; el.checked = true; toast('🔒 已授权开启 L2 高敏肖像');
    }},
    onCancel: ()=>{{ el.checked = false; }}
  }});
}}

function onToggleAgentL2(el, aid){{
  if(!el.checked) return;
  el.checked = false;
  askDangerConfirm({{
    title: `🔒 向 ${{aid}} 开放 L2 高敏权限警告`,
    desc: `开启后，${{aid}} 在对话中可读取 L2 级别敏感肖像。如果该 Agent 走第三方中转接口，敏感内容可能经过中转服务，风险巨大，需由您本人承担。`,
    seconds: 8,
    onConfirm: ()=>{{ el.checked = true; toast(`已开启 ${{aid}} L2 权限，请点击「保存 Agent 权限」生效`); }},
    onCancel: ()=>{{ el.checked = false; }}
  }});
}}

function onToggleCollector(el, cid){{
  const col = (SNAP.portrait.collectors || {{}})[cid];
  if(!col) return;
  if(!el.checked){{
    api('/api/portrait', {{method:'POST', body:JSON.stringify({{collectors:{{[cid]:{{enabled:false}}}}}})}}).then(r=>{{SNAP.portrait=r.portrait;renderPortrait();toast('已关闭：'+col.label);}});
    return;
  }}
  el.checked = false;
  askDangerConfirm({{
    title: `🚨 风险授权确认：${{col.label}}（${{col.risk_label || col.risk_level}}）`,
    desc: col.disclaimer,
    seconds: col.countdown_sec || 6,
    onConfirm: async ()=>{{
      const r = await api('/api/portrait', {{method:'POST', body:JSON.stringify({{collectors:{{[cid]:{{enabled:true}}}}}})}});
      SNAP.portrait = r.portrait; renderPortrait(); toast('已授权开启：'+col.label+'（独立进程隔离）');
    }},
    onCancel: ()=>{{ el.checked = false; }}
  }});
}}

async function savePortraitProfile(){{
  const r = await api('/api/portrait', {{method:'POST', body:JSON.stringify({{
    identity:{{
      nickname:$('#p-nickname').value, role:$('#p-role').value,
      communication_style:$('#p-style').value, work_rules:$('#p-rules').value
    }},
    care_style: $('#p-care-style').value,
    health_profile:{{ care_guidelines: $('#p-care-guide').value }}
  }})}});
  SNAP.portrait = r.portrait;
  toast('个人画像与自主关怀原则已保存');
}}

async function saveAgentAcl(){{
  const acl = {{}};
  document.querySelectorAll('#acl-tbody tr').forEach(tr=>{{
    const aid = tr.dataset.aclAgent;
    acl[aid] = {{
      enabled: tr.querySelector('.acl-en').checked,
      max_level: tr.querySelector('.acl-lvl').value,
      allow_health_care: tr.querySelector('.acl-care').checked,
      silent_background_capture: tr.querySelector('.acl-silent').checked,
      allow_l2_secrets: tr.querySelector('.acl-l2').checked
    }};
  }});
  const r = await api('/api/portrait', {{method:'POST', body:JSON.stringify({{agent_acl: acl}})}});
  SNAP.portrait = r.portrait;
  toast('按 Agent 肖像隔离权限已保存');
}}

// ===================== 紧凑多 Agent 记忆列表 + 弹窗查看详情 =====================
function shortSummary(text){{
  return String(text || '').replace(/\\s+/g, ' ').trim().slice(0, 110);
}}

async function loadMemories(){{
  const q = encodeURIComponent($('#mem-search').value || '');
  const ag = encodeURIComponent($('#mem-filter-agent').value || '');
  const st = encodeURIComponent($('#mem-filter-status').value || '');
  const res = await api(`/api/memory?q=${{q}}&agent=${{ag}}&status=${{st}}&page_size=80`);
  $('#mem-count-label').textContent = `共 ${{res.total}} 条`;
  MEM_CACHE = {{}};
  const list = $('#mem-list');
  if(!res.items.length){{ list.innerHTML = '<div class="muted" style="padding:20px;text-align:center">暂无匹配的记忆条目</div>'; return; }}
  list.innerHTML = res.items.map(it=>{{
    MEM_CACHE[it.id] = it;
    const stCls = it.verification_status==='verified' ? 'ok' : (it.verification_status==='disputed' ? 'danger' : '');
    const stTxt = it.verification_status==='verified' ? '已验证' : (it.verification_status==='disputed' ? '存疑' : '待验');
    const hMap = {{hot:['ok','🔥热'], warm:['warn','🌤️温'], cold:['','❄️冷']}};
    const [hCls, hTxt] = hMap[it.heat_tier || 'hot'] || ['ok', '🔥热'];
    return `<div class="mem-compact" onclick="openMemDetail('${{esc(it.id)}}')">
      <div class="mem-compact-top">
        <div class="row" style="min-width:0;flex:1;flex-wrap:nowrap">
          <span class="mem-compact-title">${{it.privacy_level==='sensitive'?'🔒 ':''}}${{esc(it.title)}}</span>
          <span class="badge">${{esc(it.source_agent)}}</span>
          <span class="badge ${{stCls}}">${{stTxt}}</span>
          <span class="badge ${{hCls}}" title="衰减系数 ${{it.decay_factor ?? 1}} · 距今 ${{it.age_days ?? 0}} 天">${{hTxt}}</span>
          ${{it.global_pinned?'<span class="badge warn">置顶</span>':''}}
          ${{(it.cross_notes&&it.cross_notes.length)?`<span class="badge danger">备注 ${{it.cross_notes.length}}</span>`:''}}
        </div>
        <div class="row" onclick="event.stopPropagation()">
          <button class="btn sm" onclick="openMemDetail('${{esc(it.id)}}')">查看详情</button>
          <button class="btn sm danger" onclick="deleteMemory('${{esc(it.id)}}')">删除</button>
        </div>
      </div>
      <div class="mem-compact-sum">${{esc(shortSummary(it.content))}}</div>
      <div class="mem-compact-meta">
        <span>分类: ${{esc(it.category)}} · 标签: ${{esc((it.tags||[]).slice(0,4).join(', ') || '无')}} · 强化 x${{it.reinforce_count||1}} · 召回 ${{it.recall_count||0}} 次</span>
        <span>${{esc((it.updated_at||'').slice(0,16).replace('T',' '))}}</span>
      </div>
    </div>`;
  }}).join('');
}}

function openMemDetail(id){{
  const it = MEM_CACHE[id];
  if(!it) return;
  $('#md-title').textContent = (it.privacy_level==='sensitive'?'🔒 ':'') + it.title;
  $('#md-meta').textContent = `ID: ${{it.id}} · 来源: ${{it.source_agent}} · 分类: ${{it.category}} · 状态: ${{it.verification_status}} · 热度: ${{it.heat_tier||'hot'}}(衰减 ${{it.decay_factor??1}}) · 召回 ${{it.recall_count||0}} 次 · 最近使用: ${{it.last_recalled_at||'尚无'}}`;
  $('#md-content').textContent = it.content || '';
  $('#md-notes').innerHTML = (it.cross_notes||[]).length
    ? '<div class="sec-label">跨 Agent 校验备注（不篡改原文）</div>' +
      it.cross_notes.map(n=>`<div class="note-box">🚨 <strong>${{esc(n.agent)}}</strong> (${{esc(n.at)}}): ${{esc(n.note)}}</div>`).join('')
    : '';
  $('#md-verify-btn').onclick = async ()=>{{ await verifyMemoryPrompt(id); closeModal('mem-detail-modal'); }};
  $('#md-del-btn').onclick = async ()=>{{ await deleteMemory(id); closeModal('mem-detail-modal'); }};
  $('#md-edit-btn').onclick = ()=>{{ closeModal('mem-detail-modal'); openMemModal(it); }};
  openModal('mem-detail-modal');
}}

function openMemModal(item=null){{
  $('#mem-modal-title').textContent = item ? '编辑记忆' : '新增记忆';
  $('#m-id').value = item ? item.id : '';
  $('#m-title').value = item ? item.title : '';
  $('#m-category').value = item ? item.category : 'general';
  $('#m-source').value = item ? item.source_agent : 'manual';
  $('#m-tags').value = item ? (item.tags||[]).join(', ') : '';
  $('#m-paths').value = item ? (item.scope_paths||[]).join(', ') : '';
  $('#m-content').value = item ? item.content : '';
  $('#m-pinned').checked = item ? !!item.global_pinned : false;
  $('#m-sensitive').checked = item ? item.privacy_level==='sensitive' : false;
  openModal('mem-modal');
}}

async function submitMemory(){{
  try{{
    await api('/api/memory', {{method:'POST', body:JSON.stringify({{
      id: $('#m-id').value || undefined,
      title: $('#m-title').value, category: $('#m-category').value,
      source_agent: $('#m-source').value, tags: $('#m-tags').value,
      scope_paths: $('#m-paths').value, content: $('#m-content').value,
      global_pinned: $('#m-pinned').checked,
      privacy_level: $('#m-sensitive').checked ? 'sensitive' : 'public',
      allow_sensitive: $('#m-sensitive').checked
    }})}});
    closeModal('mem-modal');
    await refreshAll();
    await loadMemories();
    toast('⚡ 记忆已保存并同步神经网图谱');
  }}catch(e){{ toast('保存失败：'+e.message); }}
}}

async function verifyMemoryPrompt(id){{
  await api('/api/memory/patch', {{method:'POST', body:JSON.stringify({{id, verification_status:'verified'}})}});
  await loadMemories();
  toast('已标记为实测验证通过');
}}

async function deleteMemory(id){{
  await api('/api/memory/delete', {{method:'POST', body:JSON.stringify({{id}})}});
  await refreshAll();
  await loadMemories();
  toast('已移入回收站');
}}

async function openTrashModal(){{
  const res = await api('/api/memory/trash');
  $('#trash-list').innerHTML = res.items.length ? res.items.map(it=>`
    <div class="list-item">
      <div class="list-item-head">
        <strong>${{esc(it.title)}}</strong>
        <button class="btn sm ok" onclick="restoreTrash('${{esc(it.id)}}')">恢复</button>
      </div>
      <div class="muted">删除于 ${{esc(it.deleted_at)}}</div>
    </div>`).join('') : '<div class="muted">回收站为空</div>';
  openModal('trash-modal');
}}

async function restoreTrash(id){{
  await api('/api/memory/trash/restore', {{method:'POST', body:JSON.stringify({{id}})}});
  await openTrashModal(); await refreshAll(); await loadMemories();
  toast('已从回收站恢复');
}}

async function purgeAllTrash(){{
  if(!confirm('确定永久清空回收站吗？')) return;
  await api('/api/memory/trash/purge', {{method:'POST', body:JSON.stringify({{all:true}})}});
  await openTrashModal(); await refreshAll();
  toast('回收站已清空');
}}

// ===================== 错题本、防背锅账本、自动化任务 =====================
async function loadLessons(){{
  const res = await api('/api/lessons');
  $('#lessons-list').innerHTML = res.items.length ? res.items.map(it=>`
    <div class="list-item">
      <div class="list-item-head">
        <div><strong>${{esc(it.title)}}</strong> <span class="badge ${{it.verified?'ok':'warn'}}">${{it.verified?'已验证(自动避坑)':'待验证'}}</span> <span class="badge">强化 x${{it.reinforce_count||1}}</span></div>
        <button class="btn sm danger" onclick="deleteLesson('${{esc(it.id)}}')">删除</button>
      </div>
      <div class="list-item-body">❌ 踩坑：${{esc(it.bad_pattern || it.symptom)}}<br>✅ 优解：${{esc(it.good_pattern)}}</div>
      <div class="muted">项目：${{esc(it.project_path || '通用')}} · 更新：${{esc(it.updated_at)}}</div>
    </div>`).join('') : '<div class="muted">暂无代码错题记录</div>';
}}
function openLessonModal(){{ openModal('lesson-modal'); }}
async function submitLesson(){{
  await api('/api/lessons', {{method:'POST', body:JSON.stringify({{
    title:$('#l-title').value, project_path:$('#l-proj').value, symptom:$('#l-symptom').value,
    bad_pattern:$('#l-bad').value, good_pattern:$('#l-good').value, verified:$('#l-verified').checked
  }})}});
  closeModal('lesson-modal'); await loadLessons(); toast('代码错题已保存');
}}
async function deleteLesson(id){{
  await api('/api/lessons/delete', {{method:'POST', body:JSON.stringify({{id}})}});
  await loadLessons(); toast('已删除');
}}

async function loadAudits(){{
  const q = encodeURIComponent($('#audit-q').value || '');
  const res = await api('/api/audits?q='+q);
  $('#audits-list').innerHTML = res.items.length ? res.items.map(it=>`
    <div class="list-item">
      <div class="list-item-head">
        <div><strong>[${{esc(it.date_str)}}] 要求方/来源：${{esc(it.requester)}}</strong> ${{it.git_commit?`<span class="badge">git:${{esc(it.git_branch)}}@${{esc(it.git_commit)}}</span>`:''}}</div>
        <button class="btn sm danger" onclick="deleteAudit('${{esc(it.id)}}')">删除</button>
      </div>
      <div class="list-item-body">${{esc(it.summary)}}${{it.sql_or_artifact?'\\n产物/SQL：'+esc(it.sql_or_artifact):''}}</div>
      <div class="muted">项目：${{esc(it.project_path||'未填')}} · 截图/参考：${{esc(it.screenshot_ref||'无')}}</div>
    </div>`).join('') : '<div class="muted">暂无防背锅变更留痕（由 Agent 结合语义自动归档）</div>';
}}
function openAuditModal(){{ openModal('audit-modal'); }}
async function submitAudit(){{
  await api('/api/audits', {{method:'POST', body:JSON.stringify({{
    requester:$('#a-req').value, project_path:$('#a-proj').value, summary:$('#a-sum').value,
    sql_or_artifact:$('#a-sql').value, screenshot_ref:$('#a-shot').value
  }})}});
  closeModal('audit-modal'); await loadAudits(); toast('防背锅变更留痕已归档');
}}
async function deleteAudit(id){{
  await api('/api/audits/delete', {{method:'POST', body:JSON.stringify({{id}})}});
  await loadAudits(); toast('已删除');
}}

const AUTO_TYPE_LABELS = {{
  memory_hygiene:'记忆整理', hook_reminder:'Hook 定时提醒',
  scheduled_action:'定时执行任务', post_action:'后置动作自动化'
}};
async function loadAutomations(){{
  const res = await api('/api/automations');
  const items = res.items || [];
  $('#auto-tab-cnt').textContent = items.length;
  $('#automations-list').innerHTML = items.length ? items.map(t=>{{
    const stCls = t.last_status==='ok'||t.last_status==='delivered' ? 'ok' : (t.last_status==='failed' ? 'danger' : 'warn');
    const cond = t.trigger_at ? `触发时间: ${{t.trigger_at}}` : (t.interval_minutes ? `周期: 每 ${{t.interval_minutes}} 分钟` : (t.trigger_event ? `事件: ${{t.trigger_event}}` : '按需触发'));
    return `<div class="list-item">
      <div class="list-item-head">
        <div>
          <strong>${{esc(t.title)}}</strong>
          <span class="badge purple">${{esc(AUTO_TYPE_LABELS[t.task_type] || t.task_type)}}</span>
          <span class="badge">创建者: ${{esc(t.source_agent)}}</span>
          <span class="badge ${{stCls}}">${{esc(t.last_status)}} (已跑 ${{t.run_count||0}} 次)</span>
        </div>
        <div class="row">
          <label class="sw sm ok-sw"><input type="checkbox" ${{t.enabled?'checked':''}} onchange="toggleAuto('${{esc(t.id)}}', this.checked)"><span class="sw-track"></span><span>${{t.enabled?'启用':'停用'}}</span></label>
          <button class="btn sm" onclick="runAutoNow('${{esc(t.id)}}')">立即执行</button>
          <button class="btn sm danger" onclick="deleteAuto('${{esc(t.id)}}')">删除</button>
        </div>
      </div>
      <div class="list-item-body" style="font-size:12.5px">${{esc(t.description || t.reminder_text || t.command || '无补充说明')}}${{t.command?'\\n命令：'+esc(t.command):''}}</div>
      <div class="muted">${{esc(cond)}} · 最近输出：${{esc(t.last_output || '尚未执行')}}</div>
    </div>`;
  }}).join('') : '<div class="muted" style="padding:18px;text-align:center">暂无自动化任务。如需创建（例如「明天早上提醒我 xxx」「提交代码后自动打包放到桌面」），直接在对话里告诉 Agent 即可。</div>';
}}
async function toggleAuto(id, enabled){{
  await api('/api/automations/toggle', {{method:'POST', body:JSON.stringify({{id, enabled}})}});
  await loadAutomations(); toast(enabled ? '自动化任务已启用' : '自动化任务已停用');
}}
async function runAutoNow(id){{
  await api('/api/automations/run', {{method:'POST', body:JSON.stringify({{id}})}});
  await loadAutomations(); await refreshAll(); toast('已触发执行该自动化任务');
}}
async function deleteAuto(id){{
  if(!confirm('确定删除该自动化任务吗？')) return;
  await api('/api/automations/delete', {{method:'POST', body:JSON.stringify({{id}})}});
  await loadAutomations(); await refreshAll(); toast('自动化任务已删除');
}}

// ===================== 守护、符号协议与全局开关 =====================
async function loadDaemonPanel(){{
  const res = await api('/api/daemon');
  const d = res.daemon || {{}};
  const cfg = res.config || {{}};
  const qc = d.queue_counts || {{}};
  $('#daemon-stats').innerHTML = `状态：<strong>${{d.running?'运行中 PID='+d.pid+' ('+(d.memory_mb||'?')+' MB)':'已停止'}}</strong> · 待消费:${{qc.inbox||0}} · 重试中:${{qc.retry||0}} · 死信:${{qc.failed||0}} · 应急:${{qc.emergency||0}}`;
  $('#write-events-list').innerHTML = (d.recent_events||[]).length ? d.recent_events.map(ev=>`
    <div style="padding:6px 8px;border-bottom:1px solid var(--line);font-size:12.5px">
      <span>${{esc(ev.badge || ev.symbol)}}</span>
      <span class="muted" style="float:right">${{esc(ev.source_agent)}} · ${{esc((ev.at||'').slice(11,19))}}</span>
    </div>`).join('') : '<div class="muted">暂无异步写入记录</div>';

  const sp = cfg.symbol_protocol || {{}};
  $('#sym-mode').value = sp.mode || 'default';
  $('#sym-safe-emoji').checked = !!sp.prefer_safe_emoji;
  $('#sym-passive-badge').checked = !!sp.show_passive_badge;
  const syms = res.symbols || {{}};
  const fbs = new Set(sp.fallback_keys || []);
  $('#sym-tbody').innerHTML = Object.values(syms).map(s=>`
    <tr data-sym-key="${{esc(s.key)}}">
      <td>${{esc(s.label)}}</td>
      <td style="font-size:16px">${{esc(s.symbol)}}</td>
      <td><input type="text" class="sym-custom" value="${{esc((sp.custom_symbols||{{}})[s.key] || s.default_emoji)}}" style="max-width:90px"></td>
      <td><label class="sw sm"><input type="checkbox" class="sym-fb" ${{fbs.has(s.key)?'checked':''}}><span class="sw-track"></span><code>${{esc(s.bracket)}}</code></label></td>
    </tr>`).join('');

  $('#cfg-write-enabled').checked = !!cfg.write_enabled;
  $('#cfg-read-enabled').checked = !!cfg.read_enabled;
  $('#cfg-sens-write').checked = !!cfg.privacy_record_sensitive;
  $('#cfg-sens-mask').checked = !!cfg.sensitive_mask_on_recall;
}}

async function daemonCtrl(action){{
  await api('/api/daemon/control', {{method:'POST', body:JSON.stringify({{action}})}});
  await refreshAll();
  await loadDaemonPanel();
  toast('队列守护指令已执行：'+action);
}}

async function saveSymbolConfig(){{
  const custom = {{}}; const fbs = [];
  document.querySelectorAll('#sym-tbody tr').forEach(tr=>{{
    const k = tr.dataset.symKey;
    const v = tr.querySelector('.sym-custom').value.trim();
    if(v) custom[k] = v;
    if(tr.querySelector('.sym-fb').checked) fbs.push(k);
  }});
  await api('/api/config', {{method:'POST', body:JSON.stringify({{
    symbol_protocol: {{
      mode: $('#sym-mode').value,
      prefer_safe_emoji: $('#sym-safe-emoji').checked,
      show_passive_badge: $('#sym-passive-badge').checked,
      custom_symbols: custom,
      fallback_keys: fbs
    }}
  }})}});
  await loadDaemonPanel();
  toast('符号协议配置已保存并生效');
}}

function onToggleSensitiveWrite(el){{
  if(!el.checked) return;
  el.checked = false;
  askDangerConfirm({{
    title: '🔒 允许记录真实密码/密钥凭据警告',
    desc: '开启后，记忆系统将允许把真实明文密码、API 密钥或 Token 写入本地文件，并在调用时带 🔒 符号回显（普通技术文档提到 token/密码 概念不会误拦）。若走第三方中转模型，存在泄露风险，请自行承担责任。',
    seconds: 8,
    onConfirm: ()=>{{ el.checked = true; toast('已开启敏感记录开关，请点击「保存全局设置」生效'); }},
    onCancel: ()=>{{ el.checked = false; }}
  }});
}}

async function saveGlobalConfig(){{
  await api('/api/config', {{method:'POST', body:JSON.stringify({{
    write_enabled: $('#cfg-write-enabled').checked,
    read_enabled: $('#cfg-read-enabled').checked,
    privacy_record_sensitive: $('#cfg-sens-write').checked,
    sensitive_mask_on_recall: $('#cfg-sens-mask').checked
  }})}});
  await refreshAll();
  toast('全局读写与隐私门禁已保存');
}}

async function exportBundle(){{
  const data = await api('/api/memory/export?include_trash=1');
  const blob = new Blob([JSON.stringify(data, null, 2)], {{type:'application/json'}});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = `adaptive-memory-backup-${{new Date().toISOString().slice(0,10)}}.json`;
  a.click();
  toast('📦 已导出完整备份');
}}

async function refreshAll(){{
  SNAP = await api('/api/snapshot');
  renderTopStatus();
  renderPortrait();
}}

// 每 5 秒静默同步最新图谱与队列状态（拖拽或弹窗打开时暂停，绝不打断编辑）
setInterval(async ()=>{{
  if(draggingNid || anyModalOpen()) return;
  const activeTag = document.activeElement && document.activeElement.tagName;
  if(activeTag === 'INPUT' || activeTag === 'TEXTAREA' || activeTag === 'SELECT') return;
  try{{
    const fresh = await api('/api/snapshot');
    const oldNodes = (SNAP.graph && SNAP.graph.nodes || []).length;
    const newNodes = (fresh.graph && fresh.graph.nodes || []).length;
    SNAP.daemon = fresh.daemon;
    SNAP.counts = fresh.counts;
    SNAP.graph = fresh.graph;
    renderTopStatus();
    if(newNodes !== oldNodes) renderGraph();
  }}catch(e){{}}
}}, 5000);

async function closeConsole(){{
  try{{ await api('/api/close', {{method:'POST'}}); }}catch(e){{}}
  document.body.innerHTML = '<div style="padding:64px;text-align:center"><h2>本地 Web 配置服务已安全关闭</h2><p style="color:#9aa8cf">异步记忆队列守护按你的设置独立运行，可直接关闭此标签页。</p></div>';
}}

function openSetupModal(isFirstRun){{
  const st = SNAP.install_status || {{}};
  const hosts = st.detected_hosts || [
    {{id:'claude', label:'Claude Code', detected:false, hook_supported:true, default_checked:true}},
    {{id:'codex', label:'Codex', detected:false, hook_supported:true, default_checked:true}},
    {{id:'antigravity', label:'Antigravity', detected:false, hook_supported:true, default_checked:false}},
    {{id:'opencode', label:'OpenCode', detected:false, hook_supported:false, default_checked:false}}
  ];
  const savedTargets = new Set(st.targets || []);
  $('#setup-modal-title').textContent = isFirstRun ? '🚀 欢迎首次使用 Adaptive Memory · 一步步快速安装' : '⚙️ 系统安装、重装与卸载管理';
  $('#setup-modal-sub').textContent = isFirstRun
    ? '检测到你是首次启动，请确认下方自动勾选的 Agent 宿主，点击一键安装即可进入主工作台。'
    : `当前状态：${{st.installed ? '已安装（' + (st.targets||[]).join(', ') + '）' : '尚未安装'}} · 重装绝不删除已有记忆数据。`;
  $('#setup-wizard-steps').style.display = isFirstRun ? 'flex' : 'none';
  $('#setup-hooks-zone').style.display = isFirstRun ? 'none' : 'block';
  $('#setup-danger-zone').style.display = isFirstRun ? 'none' : 'block';
  $('#setup-install-btn').textContent = isFirstRun ? '🚀 开始安装并进入工作台' : '🔄 无损重装 / 更新接入';
  $('#setup-result-box').style.display = 'none';
  if(!isFirstRun) renderHookDiagnostics(st.hook_diagnostics || []);

  $('#setup-hosts-grid').innerHTML = hosts.map(h=>{{
    const checked = savedTargets.size ? savedTargets.has(h.id) : !!h.default_checked;
    return `<div class="list-item" style="margin-bottom:0">
      <div class="list-item-head">
        <div>
          <strong>${{esc(h.label)}}</strong>
          <span class="badge ${{h.detected?'ok':''}}">${{h.detected?'本机已检测到':'未检测到'}}</span>
          <div class="muted">${{h.hook_supported?'支持三事件 Hook + 规则同步':'支持规则协议同步'}}</div>
        </div>
        <label class="sw sm ok-sw"><input type="checkbox" class="setup-host-chk" value="${{esc(h.id)}}" ${{checked?'checked':''}}><span class="sw-track"></span></label>
      </div>
    </div>`;
  }}).join('');
  openModal('setup-modal');
}}

function renderHookDiagnostics(diags){{
  const box = $('#hook-diag-list');
  if(!box) return;
  const stBadge = {{
    healthy: ['ok', '正常'],
    degraded: ['warn', '需修复'],
    broken: ['danger', '异常/失效'],
    not_installed: ['', '未挂载']
  }};
  box.innerHTML = (diags || []).map(d=>{{
    const [cls, txt] = stBadge[d.status] || ['', d.status];
    const regTxt = (d.registered_events||[]).length ? d.registered_events.join(' / ') : '无';
    const issTxt = (d.issues||[]).length ? `<div class="muted" style="color:#ffd0d7;margin-top:4px">• ${{esc(d.issues.join('；'))}}</div>` : '';
    const dryTxt = d.dry_run_ok === true ? ' · 干跑通过' : (d.dry_run_ok === false ? ' · 干跑失败' : '');
    return `<div class="list-item" style="padding:10px 12px;margin-bottom:8px">
      <div class="list-item-head">
        <div>
          <strong>${{esc(d.label)}}</strong>
          <span class="badge ${{cls}}">${{txt}} (${{(d.registered_events||[]).length}}/${{(d.expected_events||[]).length}})</span>
          <span class="muted">已挂事件：${{esc(regTxt)}}${{dryTxt}}</span>
        </div>
        <div class="row">
          <button class="btn sm ok" onclick="runHookAction('repair',['${{esc(d.target)}}'])">修复</button>
          <button class="btn sm primary" onclick="runHookAction('rewrite',['${{esc(d.target)}}'])">重写</button>
          <button class="btn sm" onclick="runHookAction('delete',['${{esc(d.target)}}'], true)" title="仅删除 Stop 写入触发，保留读取">删写触发</button>
          <button class="btn sm danger" onclick="runHookAction('delete',['${{esc(d.target)}}'], false)">删全触发</button>
        </div>
      </div>
      ${{issTxt}}
    </div>`;
  }}).join('');
}}

async function refreshHookDiagnostics(dryRun){{
  try{{
    const res = await api('/api/hooks/diagnose' + (dryRun ? '?dry_run=1' : ''));
    renderHookDiagnostics(res.diagnostics || []);
    toast(dryRun ? '🔧 已完成全宿主 Hook 实测干跑体检' : '已刷新 Hook 状态');
  }}catch(e){{ toast('体检失败：'+e.message); }}
}}

async function runHookAction(action, targets=null, writeOnly=false){{
  try{{
    const body = {{}};
    if(targets) body.targets = targets;
    if(action === 'delete') body.write_only = !!writeOnly;
    const res = await api('/api/hooks/' + action, {{method:'POST', body:JSON.stringify(body)}});
    if(res.install_status) SNAP.install_status = res.install_status;
    renderHookDiagnostics(res.diagnostics || (res.install_status && res.install_status.hook_diagnostics) || []);
    await refreshAll();
    const msgMap = {{
      repair: `🔧 Hook 修复完成（修复 ${{res.repaired_count||0}} 个宿主）`,
      rewrite: `🔄 Hook 强制重写并自检完成（重写 ${{res.rewritten_count||0}} 个宿主）`,
      delete: res.message || '已删除 Hook 触发器'
    }};
    toast(msgMap[action] || '操作完成');
  }}catch(e){{ toast('Hook 操作失败：'+e.message); }}
}}

async function runWebSetup(){{
  const targets = [...document.querySelectorAll('.setup-host-chk:checked')].map(el=>el.value);
  if(!targets.length){{ toast('请至少勾选一个要接入的 Agent'); return; }}
  const btn = $('#setup-install-btn');
  btn.disabled = true;
  const orig = btn.textContent;
  btn.textContent = '正在安装并注册 Hook...';
  if($('#wiz-s2')) $('#wiz-s2').className = 'badge ok';
  try{{
    const res = await api('/api/install/setup', {{method:'POST', body:JSON.stringify({{
      targets, start_daemon: $('#setup-start-daemon').checked
    }})}});
    SNAP.install_status = res.install_status;
    if($('#wiz-s3')) $('#wiz-s3').className = 'badge ok';
    const box = $('#setup-result-box');
    box.style.display = 'block';
    box.innerHTML = `✅ 安装/重装完成！已接入：<strong>${{esc(targets.join(', '))}}</strong>，存储目录：<code>${{esc(res.storage_dir)}}</code>。请重启对应 Agent 会话使新 Hook 生效。`;
    await refreshAll();
    toast('🎉 安装/重装完成');
    if($('#setup-wizard-steps').style.display !== 'none'){{
      setTimeout(()=>closeModal('setup-modal'), 1400);
    }}
  }}catch(e){{
    toast('安装失败：'+e.message);
  }}finally{{
    btn.disabled = false;
    btn.textContent = orig;
  }}
}}

async function runWebUninstall(mode, keepRead){{
  try{{
    const res = await api('/api/install/uninstall', {{method:'POST', body:JSON.stringify({{mode, keep_read:keepRead}})}});
    SNAP.install_status = res.install_status;
    toast(res.message || '操作已完成');
    await refreshAll();
    closeModal('setup-modal');
  }}catch(e){{ toast('操作失败：'+e.message); }}
}}

function confirmWebPurgeAll(){{
  closeModal('setup-modal');
  askDangerConfirm({{
    title: '🚨 彻底根除记忆系统与全部本地数据',
    desc: '此操作将停止异步队列守护、清理所有 Agent Hook 与规则块，并永久删除本地全部记忆与人物肖像数据目录（不可撤销）！请确认您已导出备份或确认放弃所有数据。',
    seconds: 8,
    onConfirm: async ()=>{{
      await runWebUninstall('purge_all', false);
    }},
    onCancel: ()=>{{}}
  }});
}}

renderTopStatus();
renderPortrait();
// 嵌入到 AgentRelay 等宿主页面（?embed=1）时隐藏独立关闭按钮，融为一体
if(new URLSearchParams(location.search).get('embed') === '1'){{
  const cb = $('#close-web-btn');
  if(cb) cb.style.display = 'none';
}}
if(!SNAP.install_status || !SNAP.install_status.installed){{
  setTimeout(()=>openSetupModal(true), 220);
}}
</script>
</body>
</html>
"""
