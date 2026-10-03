# Agora: Next Features & UI/UX Improvements

> Research-backed improvement proposals for the Agora multi-model deliberation platform.
> All findings sourced from official documentation and first-party APIs.
>
> **STATUS — read this first.** This document is the *research* behind the UI/SSE
> choices, not a to-do list of unbuilt work. Shipped since it was written:
> **§1** (SSE `id:` fields, `retry:`, heartbeat comments), **§3** (markdown via
> marked + DOMPurify + highlight.js), **§5** (SQLite WAL mode). Partially
> shipped: §2 and §7 (phase/status model, per-card aria-live, keyboard
> shortcuts). See `README.md` for what actually ships — several items below are
> marked "Recommended Next Step" and are already done.

---

## 1. FastAPI StreamingResponse Patterns

### Current State
Agora uses `StreamingResponse` with `text/event-stream` for SSE. The SSE protocol (HTML Living Standard §9.2) defines specific fields that improve reliability.

### Key Improvements

#### a) Last-Event-ID for Connection Recovery
The SSE spec mandates that clients send `Last-Event-ID` on reconnect. Per the [HTML Living Standard §9.2.4](https://html.spec.whatwg.org/multipage/server-sent-events.html#the-last-event-id-header):
> "When the user agent is to reestablish the connection, the user agent must run the following steps... If last event ID string is not the empty string, include a `Last-Event-ID` header with the last event ID string."

**Server-side implementation:**
```python
from fastapi import Request, StreamingResponse
from fastapi.responses import StreamingResponse
import uuid, time

async def stream_events(request: Request):
    last_event_id = request.headers.get("last-event-id", "")
    # Resume from last_event_id if provided
    start_from = get_resume_point(last_event_id) if last_event_id else 0
    
    event_id = 0
    while True:
        if await request.is_disconnected():
            break
        event_id += 1
        data = await get_next_chunk(start_from + event_id)
        
        # SSE format per spec: field + value + double newline
        yield f"id: {event_id}\ndata: {json.dumps(data)}\n\n"
        
        # Heartbeat every 15 seconds (keep-alive)
        # SSE spec: empty comment lines reset the connection timeout
        yield ": heartbeat\n\n"
```

**Client-side with EventSource:**
```javascript
// MDN: https://developer.mozilla.org/en-US/docs/Web/API/EventSource
const evtSource = new EventSource("/api/stream");

// EventSource automatically sends Last-Event-ID on reconnect
evtSource.onmessage = (event) => {
    console.log("Event ID:", event.lastEventId);
    console.log("Data:", JSON.parse(event.data));
};

evtSource.onerror = (err) => {
    console.error("Reconnecting...", evtSource.readyState);
    // readyState: 0=CONNECTING, 1=OPEN, 2=CLOSED
};
```

#### b) Retry Interval (reconnect-timeout)
The SSE spec defines the `retry` field to control client reconnection delay:
> "If the field value is the string representation of a number, then that number is the reconnection time... The user agent must set the reconnection time to that value." ([§9.2.6](https://html.spec.whatwg.org/multipage/server-sent-events.html#event-stream-interpretation))

```python
# Set reconnection timeout to 3 seconds
yield "retry: 3000\n\n"

# Per MDN: EventSource reconnects automatically; retry field controls the delay
```

#### c) Heartbeat Pings
Per MDN's [Using Server-Sent Events](https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events/Using_server-sent_events):
> "The server-side script needs to respond using the MIME type `text/event-stream`... Each notification is sent as a block of text terminated by a pair of newlines."

Empty comment lines (`:` prefix) serve as heartbeats without triggering client events:
```python
async def heartbeat_stream():
    yield "retry: 5000\n\n"
    while True:
        yield ": heartbeat\n\n"  # Comment line = keep-alive, no client event
        await asyncio.sleep(15)
```

#### d) FastAPI StreamingResponse Details
From [FastAPI Custom Response docs](https://fastapi.tiangolo.com/advanced/custom-response/#streamingresponse):
```python
from fastapi.responses import StreamingResponse

# StreamingResponse accepts an async generator
async def generate():
    yield b"chunk1\n"
    yield b"chunk2\n"

@app.get("/stream")
async def stream():
    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # Disable nginx buffering
        }
    )
```

### Recommended Next Step
Add `id:` fields to all SSE events, implement `retry: 3000` on stream start, add heartbeat comments every 15s, and handle `Last-Event-ID` for reconnection. This is ~30 lines of changes to the existing streaming endpoint.

---

## 2. Web UI for Streaming Chat/Agent Interfaces

### Vercel AI SDK Patterns

From [AI SDK UI: Chatbot docs](https://sdk.vercel.ai/docs/ai-sdk-ui/chatbot):

**Status-based UI management:**
```javascript
const { messages, sendMessage, status, stop } = useChat({
  transport: new DefaultChatTransport({ api: '/api/chat' }),
});

// status values: 'submitted' | 'streaming' | 'ready' | 'error'
// Use for:
// - Spinner while submitted
// - Stop button while streaming
// - Disable input while not ready
```

**Message parts model (recommended over content string):**
```javascript
{messages.map(message => (
  <div key={message.id}>
    {message.parts.map((part, index) =>
      part.type === 'text' ? <span key={index}>{part.text}</span> : null,
    )}
  </div>
))}
```

From [AI SDK Stream Protocols](https://sdk.vercel.ai/docs/ai-sdk-ui/stream-protocol), the Data Stream Protocol uses typed SSE events:
```
data: {"type":"start","messageId":"..."}
data: {"type":"text-start","id":"msg_abc"}
data: {"type":"text-delta","id":"msg_abc","delta":"Hello"}
data: {"type":"text-end","id":"msg_abc"}
data: [DONE]
```

### Open WebUI Patterns (149k ⭐)
From [open-webui/open-webui](https://github.com/open-webui/open-webui):
- **Svelte-based frontend** with streaming response handling
- Uses `fetch` with `ReadableStream` for SSE parsing
- Auto-scroll with "scroll to bottom" button when user scrolls up
- Message grouping by conversation turns
- Latency indicators per response (time-to-first-token, total time)

### Key Patterns for Agora

**Auto-scroll with user override:**
```javascript
// Detect if user scrolled away from bottom
let autoScroll = true;
chatContainer.addEventListener('scroll', () => {
  const atBottom = chatContainer.scrollHeight - chatContainer.scrollTop 
                   <= chatContainer.clientHeight + 50;
  autoScroll = atBottom;
});

function appendChunk(text) {
  if (autoScroll) {
    chatContainer.scrollTop = chatContainer.scrollHeight;
  }
}
```

**Latency indicator:**
```javascript
// Track time-to-first-token (TTFT)
const streamStart = performance.now();
const ttft = performance.now() - streamStart;
panel.querySelector('.latency').textContent = `${ttft.toFixed(0)}ms TTFT`;
```

### Recommended Next Step
Adopt the Vercel AI SDK's status model (`submitted` → `streaming` → `ready`) for each council member panel. Add TTFT display per panel. Add a "scroll lock" toggle button so users can pause auto-scroll during long streams.

---

## 3. marked.js and DOMPurify Advanced Features

### marked.js Streaming & Extensions

From [marked.js Documentation](https://marked.js.org/):

**Marked is a low-level markdown compiler built for speed** — it has zero dependencies and implements all markdown features from CommonMark, GFM, and Markdown 1.0.

**Key options for streaming:**
```javascript
marked.use({
  gfm: true,        // GitHub Flavored Markdown (tables, task lists, strikethrough)
  breaks: true,     // Convert \n to <br> (GitHub comment behavior)
  pedantic: false,  // Don't conform to original markdown.pl bugs
});
```

**Extension system** ([marked.pro](https://marked.js.org/using_pro)):
```javascript
// Syntax highlighting via marked-highlight
import { markedHighlight } from "marked-highlight";
import hljs from 'highlight.js';

marked.use(markedHighlight({
  langPrefix: 'hljs language-',
  highlight(code, lang) {
    const language = hljs.getLanguage(lang) ? lang : 'plaintext';
    return hljs.highlight(code, { language }).value;
  }
}));
```

**Official extensions relevant to Agora:**
| Extension | Package | Use Case |
|-----------|---------|----------|
| `marked-highlight` | `marked-highlight` | Code syntax highlighting (highlight.js/prism) |
| `marked-extended-tables` | `marked-extended-tables` | Column/row spanning, multi-row headers |
| `marked-footnote` | `marked-footnote` | GFM footnotes |
| `marked-gfm-heading-id` | `marked-gfm-heading-id` | Auto heading IDs with github-slugger |
| `marked-katex-extension` | `marked-katex-extension` | LaTeX math rendering |
| `marked-shiki` | `marked-shiki` | Shiki syntax highlighting (alternative to highlight.js) |
| `marked-emoji` | `marked-emoji` | GitHub-style emoji |
| `marked-alert` | `marked-alert` | GFM alerts (note, tip, warning, etc.) |

**Streaming partial markdown:**
Marked re-parses the full string each time `marked.parse()` is called. For streaming, you must call it on the accumulated buffer:
```javascript
// Re-parse full accumulated markdown on each chunk
function onChunk(accumulatedMarkdown) {
  const html = marked.parse(accumulatedMarkdown);
  panel.innerHTML = DOMPurify.sanitize(html);
}
```

**Hooks for preprocessing:**
```javascript
marked.use({
  hooks: {
    preprocess(markdown) {
      // Process markdown before parsing (e.g., front-matter)
      return markdown;
    },
    postprocess(html) {
      // Process HTML after parsing (e.g., add anchors)
      return html;
    }
  }
});
```

**Walk tokens for transforms:**
```javascript
marked.use({
  walkTokens(token) {
    if (token.type === 'heading') {
      token.depth = Math.min(token.depth + 1, 6); // Shift headings
    }
  }
});
```

### DOMPurify

From [cure53/DOMPurify](https://github.com/cure53/DOMPurify) (17.3k ⭐):

```javascript
// Basic usage
DOMPurify.sanitize(dirty); // returns clean HTML string

// Allow specific tags/attributes
DOMPurify.sanitize(dirty, {
  ALLOWED_TAGS: ['p', 'br', 'strong', 'em', 'code', 'pre', 'a', 'img', 'h1', 'h2', 'h3', 'table', 'tr', 'td', 'th'],
  ALLOWED_ATTR: ['href', 'src', 'alt', 'class', 'title'],
});

// Hooks for post-processing
DOMPurify.addHook('afterSanitizeElements', (node) => {
  // Add target="_blank" to all links
  if (node.tagName === 'A') {
    node.setAttribute('target', '_blank');
    node.setAttribute('rel', 'noopener noreferrer');
  }
});
```

### Recommended Next Step
Add `marked-highlight` with highlight.js for code blocks. Enable `marked-extended-tables` for better table rendering. Use DOMPurify hooks to add `target="_blank"` to links and `loading="lazy"` to images. For streaming, debounce re-parsing to every 100ms to avoid performance issues.

---

## 4. CSS/UI Patterns for Debate/Council Interfaces

### Card-Based Multi-Agent Layouts

**CSS Grid for 6-member responsive grid:**
```css
.council-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: var(--gap, 12px);
}

/* Responsive: 2 columns on tablet, 1 on mobile */
@media (max-width: 900px) {
  .council-grid { grid-template-columns: repeat(2, 1fr); }
}
@media (max-width: 600px) {
  .council-grid { grid-template-columns: 1fr; }
}
```

### Visual Disagreement Indicators

**Status/consensus visualization:**
```css
.member-card[data-consensus="agree"]    { border-left: 3px solid #22c55e; }
.member-card[data-consensus="disagree"] { border-left: 3px solid #ef4444; }
.member-card[data-consensus="neutral"]  { border-left: 3px solid #eab308; }
.member-card[data-state="streaming"]    { animation: pulse-border 2s infinite; }

@keyframes pulse-border {
  0%, 100% { border-color: var(--accent); }
  50%      { border-color: transparent; }
}
```

### Latency/Cost Gauges

**Per-member latency indicator:**
```html
<div class="member-meta">
  <span class="latency-badge" data-latency="fast">⚡ 120ms</span>
  <span class="token-count">📊 342 tokens</span>
  <span class="cost-estimate">$0.002</span>
</div>
```

```css
.latency-badge {
  font-size: 0.75rem;
  padding: 2px 8px;
  border-radius: 12px;
  background: var(--card);
}
.latency-badge[data-latency="fast"]  { color: #22c55e; }
.latency-badge[data-latency="slow"]  { color: #ef4444; }
.latency-badge[data-latency="medium"] { color: #eab308; }
```

### Keyboard Shortcuts

```javascript
// Keyboard navigation for card grid
document.addEventListener('keydown', (e) => {
  if (e.key >= '1' && e.key <= '6') {
    focusMemberPanel(parseInt(e.key) - 1);
  }
  if (e.key === 'v' && !e.ctrlKey && !e.metaKey) {
    toggleVotingPanel();
  }
  if (e.key === 'Enter' && e.ctrlKey) {
    submitDeliberation();
  }
  if (e.key === 'Escape') {
    collapseAllPanels();
  }
});
```

### Mobile-First Responsive Design

```css
/* Stack cards vertically on mobile */
@media (max-width: 600px) {
  .council-grid {
    grid-template-columns: 1fr;
    gap: 8px;
  }
  .member-card {
    min-height: auto; /* Let content dictate height */
  }
  .input-area {
    position: fixed;
    bottom: 0;
    width: 100%;
    padding: 8px;
    background: var(--bg);
    border-top: 1px solid var(--border);
  }
}
```

### Recommended Next Step
Add `data-consensus` attributes to member cards during deliberation. Implement the keyboard shortcut system with a `?` help overlay. Add latency badges that update in real-time during streaming.

---

## 5. SQLite WAL Mode

### Current Problem
Agora uses `sqlite3.connect()` directly. The async background deliberation writes to SQLite while the stats dashboard reads — this causes `SQLITE_BUSY` errors under the default rollback journal mode.

### WAL Mode Benefits

From [SQLite WAL docs](https://www.sqlite.org/wal.html):

> **Advantages:**
> 1. WAL is significantly faster in most scenarios.
> 2. WAL provides more concurrency as **readers do not block writers and a writer does not block readers**. Reading and writing can proceed concurrently.
> 3. Disk I/O operations tend to be more sequential using WAL.
> 4. WAL uses many fewer fsync() operations.

> **Key concurrency detail:**
> "When a read operation begins on a WAL-mode database, it first remembers the location of the last valid commit record in the WAL... each reader can potentially have its own end mark. But for any particular reader, the end mark is unchanged for the duration of the transaction, thus ensuring that a single read transaction only sees the database content as it existed at a single point in time."

### Implementation

```python
import sqlite3

def get_db():
    """Get a SQLite connection with WAL mode enabled."""
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL")    # Enable WAL
    conn.execute("PRAGMA synchronous=NORMAL")   # Faster commits (slightly less durable)
    conn.execute("PRAGMA busy_timeout=5000")    # Wait up to 5s on lock
    conn.row_factory = sqlite3.Row
    return conn

# Use in all DB operations
@app.get("/api/stats")
async def stats():
    conn = get_db()
    try:
        sessions = conn.execute("SELECT * FROM sessions ORDER BY created_at DESC").fetchall()
        return {"sessions": [dict(s) for s in sessions]}
    finally:
        conn.close()
```

**Important caveats from the WAL spec:**
1. All processes must be on the same host (no network filesystems) — fine for Agora.
2. WAL creates `-wal` and `-shm` files alongside the database.
3. A long-running read transaction can block checkpointing (but not other reads/writes).
4. **WAL-Reset Bug (fixed in 3.51.3):** Rare corruption when two connections write/checkpoint simultaneously. Update to SQLite ≥3.51.3 or ≥3.44.6.

```bash
# Check SQLite version
python3 -c "import sqlite3; print(sqlite3.sqlite_version)"
```

### Recommended Next Step
Add `PRAGMA journal_mode=WAL` and `PRAGMA busy_timeout=5000` to the database initialization in `db_init()`. This is a 2-line change that immediately enables concurrent reads during writes. Verify SQLite version is ≥3.44.6.

---

## 6. Streaming JSON Parsing

### Current Pattern
The UI does `line.split('\n')` + `JSON.parse()` per SSE event — this is the standard approach and is correct for SSE.

### Better Patterns Available

#### a) EventSource API (Recommended)
Per [MDN EventSource](https://developer.mozilla.org/en-US/docs/Web/API/EventSource):
```javascript
// EventSource handles SSE parsing automatically
const evtSource = new EventSource("/api/stream");

evtSource.onmessage = (event) => {
  const data = JSON.parse(event.data);  // Already extracted by EventSource
  updatePanel(data);
};

// Named events for different data types
evtSource.addEventListener("token", (event) => {
  const { member_id, text } = JSON.parse(event.data);
  appendToPanel(member_id, text);
});

evtSource.addEventListener("status", (event) => {
  const { member_id, state } = JSON.parse(event.data);
  updateMemberStatus(member_id, state);
});
```

**EventSource advantages over manual fetch+parse:**
- Built-in reconnection with `Last-Event-ID`
- Automatic SSE protocol parsing (id, event, data, retry fields)
- No manual line splitting needed
- Browser-managed connection pooling

**EventSource limitations:**
- Cannot send POST requests (only GET)
- Limited to 6 connections per browser per domain on HTTP/1.1 (no limit on HTTP/2)
- Cannot set custom headers

#### b) fetch + ReadableStream (For POST requests)
Per [MDN ReadableStream](https://developer.mozilla.org/en-US/docs/Web/API/ReadableStream):
```javascript
// Use when you need POST body (EventSource only supports GET)
async function streamWithFetch(url, body) {
  const response = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    
    buffer += decoder.decode(value, { stream: true });
    
    // Parse complete SSE messages from buffer
    const lines = buffer.split('\n');
    buffer = lines.pop(); // Keep incomplete line in buffer
    
    for (const line of lines) {
      if (line.startsWith('data: ')) {
        const data = JSON.parse(line.slice(6));
        handleEvent(data);
      }
    }
  }
}
```

**ReadableStream async iteration (simpler):**
```javascript
// Modern pattern using for-await-of
for await (const chunk of response.body) {
  const text = new TextDecoder().decode(chunk);
  processSSEChunk(text);
}
```

#### c) JSON.parse Reviver for Type Coercion
Per [MDN JSON.parse](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/JSON/parse):
```javascript
// Use reviver to transform values during parsing
JSON.parse(event.data, (key, value, context) => {
  if (key === 'tokens' && typeof value === 'number') {
    return value; // Keep as number
  }
  if (key === 'timestamp') {
    return new Date(value); // Convert to Date object
  }
  return value;
});
```

### Recommended Next step
Since Agora uses POST for deliberation requests, stick with `fetch` + `ReadableStream` but improve the buffer handling to properly split on `\n\n` (double newline = SSE message boundary) rather than single `\n`. Consider using `EventSource` for the stats/monitoring stream which is GET-only.

---

## 7. Accessibility

### ARIA Live Regions for Streaming Content

Per [MDN aria-live](https://developer.mozilla.org/en-US/docs/Web/Accessibility/ARIA/Attributes/aria-live):

> "When content changes after initial load, assistive technology (AT) users may not 'see' the changes... The `aria-live` attribute enables developers to inform the user of updates."

**Values:**
- `polite` — "updates should be presented at the next graceful opportunity, such as at the end of speaking the current sentence"
- `assertive` — "updates to the region have the highest priority and should be presented to the user immediately"
- `off` (default) — "updates should not be presented unless the user is focused on that region"

**For streaming AI responses (use `polite`):**
```html
<!-- Live region for streaming content -->
<div 
  role="status" 
  aria-live="polite" 
  aria-atomic="false"
  class="member-response"
  id="response-herald"
>
  <!-- Streaming text appended here -->
</div>

<!-- For status updates (lighter weight) -->
<div role="status" aria-live="polite" class="member-status">
  ⚡ The Herald is thinking...
</div>
```

### ARIA Roles for Multi-Agent Interface

Per [MDN WAI-ARIA Roles](https://developer.mozilla.org/en-US/docs/Web/Accessibility/ARIA/Roles):

**Live region roles (Category 4):**
- `status` — advisory information (use for member status, latency)
- `log` — sequential updates (use for streaming response text)
- `timer` — numerical counter (use for elapsed time)
- `alert` — important time-sensitive info (use for errors)

**Widget roles for cards:**
```html
<!-- Member card with proper semantics -->
<div 
  role="article" 
  aria-label="The Herald response"
  aria-busy="true"  <!-- Set to false when streaming completes -->
  class="member-card"
>
  <h3 role="heading" aria-level="3">⚡ The Herald</h3>
  <div role="status" class="member-role">Classifies & routes</div>
  <div role="log" aria-live="polite" class="response-text">
    <!-- Streaming content -->
  </div>
  <div role="status" class="member-meta">
    <span class="latency">120ms</span>
    <span class="tokens">342 tokens</span>
  </div>
</div>
```

### Keyboard Navigation for Card Grid

```html
<!-- Use roving tabindex for card grid -->
<div role="grid" aria-label="Council members" class="council-grid">
  <div role="gridcell" tabindex="0" aria-label="The Herald, Classifies & routes">
    <!-- Card content -->
  </div>
  <div role="gridcell" tabindex="-1" aria-label="The Scholar, Long context">
    <!-- Card content -->
  </div>
  <!-- ... -->
</div>
```

```javascript
// Arrow key navigation within grid
grid.addEventListener('keydown', (e) => {
  const cells = [...grid.querySelectorAll('[role="gridcell"]')];
  const current = document.activeElement;
  const index = cells.indexOf(current);
  
  let next;
  switch (e.key) {
    case 'ArrowRight': next = cells[index + 1]; break;
    case 'ArrowLeft':  next = cells[index - 1]; break;
    case 'ArrowDown':  next = cells[index + 3]; break; // 3 columns
    case 'ArrowUp':    next = cells[index - 3]; break;
    case 'Home':       next = cells[0]; break;
    case 'End':        next = cells[cells.length - 1]; break;
  }
  
  if (next) {
    current.setAttribute('tabindex', '-1');
    next.setAttribute('tabindex', '0');
    next.focus();
    e.preventDefault();
  }
});
```

### Focus Management

```javascript
// Manage focus during streaming
function onStreamStart(memberId) {
  const card = document.getElementById(`card-${memberId}`);
  card.setAttribute('aria-busy', 'true');
  // Don't steal focus — screen reader users are reading
}

function onStreamComplete(memberId) {
  const card = document.getElementById(`card-${memberId}`);
  card.setAttribute('aria-busy', 'false');
  // Announce completion
  const status = card.querySelector('[role="status"]');
  status.textContent = `${card.dataset.name} response complete`;
}
```

### Recommended Next Step
Add `role="status"` and `aria-live="polite"` to each member's response div. Add `aria-busy` toggling during streaming. Implement arrow-key navigation in the card grid. This improves accessibility without visual changes.

---

## 8. Open-Source Multi-Agent UI Examples

### CrewAI
From [crewAIInc/crewAI](https://github.com/crewAIInc/crewAI) (57.5k ⭐):
- **Python framework** for role-playing autonomous AI agents
- No built-in web UI — focuses on programmatic orchestration
- Agents have `role`, `goal`, `backstory` attributes (similar to Agora's member definitions)
- Crews execute tasks sequentially or in parallel
- **UI inspiration:** CrewAI Cloud (app.crewai.com) shows agent execution logs with status, timing, and output per agent

### AutoGen Studio
From [microsoft/autogen](https://github.com/microsoft/autogen/tree/main/python/packages/autogen-studio) (60.7k ⭐):
- **React frontend** with FastAPI backend (same stack as Agora!)
- Features: agent workflow designer, session management, real-time chat
- **Key patterns:**
  - Agent cards with role descriptions and capabilities
  - Team composition view (who talks to whom)
  - Session history with message threading
  - "Studio Lite" for rapid prototyping without database
- **UI layout:** Sidebar for agent/team management, main area for chat, bottom panel for tool outputs

### LangGraph Studio
From [langchain-ai/langgraph](https://github.com/langchain-ai/langgraph):
- Visual graph editor for agent workflows
- Shows agent communication as a directed graph
- Real-time execution visualization with node highlighting
- State inspection at each step
- **Key pattern:** Graph-based visualization of multi-agent coordination (nodes = agents, edges = message flow)

### Hermes Agent Desktop App
The Hermes desktop app itself demonstrates:
- Multi-pane layout with terminal, preview, and chat
- Real-time streaming with markdown rendering
- Project-based workspace switching
- MCP server integration for tool access

### Patterns Worth Adopting for Agora

| Pattern | Source | Agora Application |
|---------|--------|-------------------|
| Agent cards with role/goal | CrewAI | Already have member cards — add "goal" field |
| Session history threading | AutoGen Studio | Add conversation history sidebar |
| Real-time execution graph | LangGraph Studio | Add a "flow view" showing message routing between members |
| Tool output panel | AutoGen Studio | Show token usage, latency, cost per member |
| Team composition editor | AutoGen Studio | Drag-and-drop member configuration |

### Recommended Next Step
Add a "deliberation flow" visualization panel that shows which members have responded, who cited whom, and the current round. This could be a simple state diagram using CSS (no library needed) — nodes for members, edges for citations, with color coding for agreement/disagreement.

---

## Summary of Priority Recommendations

1. **Quick wins (< 1 hour):** SQLite WAL mode, heartbeat pings, ARIA live regions
2. **Medium effort (half day):** EventSource reconnection, marked-highlight, keyboard shortcuts
3. **Larger features (1-2 days):** Deliberation flow visualization, streaming latency indicators, scroll management
4. **Architecture (multi-day):** Full Vercel AI SDK-style stream protocol, AutoGen Studio-inspired session history, LangGraph-style flow view

---

## Primary Source URLs

- FastAPI StreamingResponse: https://fastapi.tiangolo.com/advanced/custom-response/#streamingresponse
- SSE Spec (HTML Living Standard): https://html.spec.whatwg.org/multipage/server-sent-events.html
- MDN EventSource: https://developer.mozilla.org/en-US/docs/Web/API/EventSource
- MDN Using SSE: https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events/Using_server-sent_events
- Vercel AI SDK Chatbot: https://sdk.vercel.ai/docs/ai-sdk-ui/chatbot
- Vercel AI SDK Stream Protocols: https://sdk.vercel.ai/docs/ai-sdk-ui/stream-protocol
- marked.js Documentation: https://marked.js.org/
- marked.js Extensions: https://marked.js.org/using_advanced
- marked.js Custom Extensions: https://marked.js.org/using_pro
- DOMPurify: https://github.com/cure53/DOMPurify
- SQLite WAL: https://www.sqlite.org/wal.html
- MDN ReadableStream: https://developer.mozilla.org/en-US/docs/Web/API/ReadableStream
- MDN JSON.parse: https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/JSON/parse
- MDN aria-live: https://developer.mozilla.org/en-US/docs/Web/Accessibility/ARIA/Attributes/aria-live
- MDN WAI-ARIA Roles: https://developer.mozilla.org/en-US/docs/Web/Accessibility/ARIA/Roles
- Open WebUI: https://github.com/open-webui/open-webui
- CrewAI: https://github.com/crewAIInc/crewAI
- AutoGen Studio: https://github.com/microsoft/autogen/tree/main/python/packages/autogen-studio
- LangGraph: https://github.com/langchain-ai/langgraph
