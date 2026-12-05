// An MCP Apps view (extension io.modelcontextprotocol/ui): a Skilder App or card, shown
// in a sandboxed iframe. The page comes from the backend (/apps/resource); the bridge
// sends it the tool's input and result, and answers its requests: its tool calls go
// to Skilder through /apps/call, links open in a new tab, its size sets the height.
// Spec: https://modelcontextprotocol.io/specification/draft/extensions/apps

import { AppBridge, PostMessageTransport, buildAllowAttribute } from '@modelcontextprotocol/ext-apps/app-bridge'
import { useEffect, useRef, useState } from 'react'
import { callViewTool, getViewPage } from './api.js'

const HOST = { name: 'Helvox', version: '0.1.0' }
const INITIAL_HEIGHT = 140
const MAX_HEIGHT = 900
// No allow-same-origin: the page gets an opaque origin, so it cannot read Helvox's
// cookies, storage or DOM, or call the API as the user. Only through the bridge.
const SANDBOX = 'allow-scripts allow-forms allow-popups allow-popups-to-escape-sandbox'

// Helvox's dark theme, as the MCP Apps style variables (see index.css).
const STYLES = {
  variables: {
    '--color-background-primary': '#1c1c1c',
    '--color-background-secondary': '#171717',
    '--color-background-tertiary': '#262626',
    '--color-text-primary': '#ececec',
    '--color-text-secondary': '#9b9b9b',
    '--color-border-primary': '#2e2e2e',
    '--color-border-secondary': '#262626',
    '--font-sans': "'Inter Variable', Inter, system-ui, -apple-system, 'Segoe UI', sans-serif",
  },
}

/** The page's Content-Security-Policy: inline code only, plus the domains it declares. */
function contentSecurityPolicy(csp = {}) {
  const list = (domains) => (domains ?? []).join(' ')
  return [
    "default-src 'none'",
    `script-src 'unsafe-inline' ${list(csp.resourceDomains)}`,
    `style-src 'unsafe-inline' ${list(csp.resourceDomains)}`,
    `img-src data: blob: ${list(csp.resourceDomains)}`,
    `font-src data: ${list(csp.resourceDomains)}`,
    `media-src data: blob: ${list(csp.resourceDomains)}`,
    `connect-src ${list(csp.connectDomains) || "'none'"}`,
    `frame-src ${list(csp.frameDomains) || "'none'"}`,
    `base-uri ${list(csp.baseUriDomains) || "'none'"}`,
  ].join('; ')
}

function withPolicy(html, csp) {
  const meta = `<meta http-equiv="Content-Security-Policy" content="${contentSecurityPolicy(csp)}">`
  return /<head[^>]*>/i.test(html) ? html.replace(/<head[^>]*>/i, (head) => head + meta) : meta + html
}

/**
 * `view`: an AppView from the backend { resource_uri, tool, arguments, result, session_id }.
 * `onMessage(text)`: the view asks to post a message in the chat as the user (optional).
 */
export default function McpAppView({ view: initialView, onMessage, title = 'Skilder view' }) {
  // The final answer brings the same view again as a new object: the page in the
  // iframe initializes only once, so the bridge stays on the first one.
  const [view] = useState(initialView)
  const iframe = useRef(null)
  const [page, setPage] = useState(null)
  const [srcDoc, setSrcDoc] = useState(null)
  const [height, setHeight] = useState(INITIAL_HEIGHT)
  const [failed, setFailed] = useState(false)
  const onMessageRef = useRef(onMessage)
  onMessageRef.current = onMessage

  useEffect(() => {
    let active = true
    getViewPage(view.resource_uri).then(
      (loaded) => active && setPage(loaded),
      (error) => {
        console.error('[MCP Apps] page unavailable', view.resource_uri, error)
        if (active) setFailed(true)
      },
    )
    return () => {
      active = false
    }
  }, [view.resource_uri])

  // The bridge listens before the page loads, so the view's ui/initialize is not missed.
  useEffect(() => {
    const frame = iframe.current?.contentWindow
    if (!page || !frame) return
    const bridge = new AppBridge(
      null,
      HOST,
      {
        openLinks: {},
        serverTools: {},
        serverResources: {},
        logging: {},
        ...(onMessageRef.current && { message: { text: {} } }),
        sandbox: { csp: page.csp, permissions: page.permissions },
      },
      {
        hostContext: {
          toolInfo: { tool: view.tool },
          theme: 'dark',
          styles: STYLES,
          displayMode: 'inline',
          availableDisplayModes: ['inline'],
          containerDimensions: { width: iframe.current.clientWidth, maxHeight: MAX_HEIGHT },
          locale: navigator.language,
          timeZone: Intl.DateTimeFormat().resolvedOptions().timeZone,
          platform: 'web',
        },
      },
    )
    bridge.oninitialized = () => {
      bridge.sendToolInput({ arguments: view.arguments })
      bridge.sendToolResult(view.result)
    }
    bridge.oncalltool = ({ name, arguments: args }) => callViewTool(name, args, view.session_id)
    bridge.onreadresource = async ({ uri }) => {
      const { html } = await getViewPage(uri)
      return { contents: [{ uri, mimeType: 'text/html;profile=mcp-app', text: html }] }
    }
    bridge.onlistresources = async () => ({ resources: [] })
    bridge.onopenlink = async ({ url }) => {
      if (!/^https?:\/\//i.test(url)) return { isError: true }
      window.open(url, '_blank', 'noopener,noreferrer')
      return {}
    }
    bridge.onmessage = async ({ content }) => {
      const text = (content ?? []).filter((c) => c.type === 'text').map((c) => c.text).join('\n').trim()
      if (!text || !onMessageRef.current) return { isError: true }
      onMessageRef.current(text)
      return {}
    }
    bridge.onrequestdisplaymode = async () => ({ mode: 'inline' })
    bridge.onsizechange = ({ height: h }) => {
      if (h) setHeight(Math.min(Math.ceil(h), MAX_HEIGHT))
    }
    let closed = false
    bridge
      .connect(new PostMessageTransport(frame, frame))
      .then(() => !closed && setSrcDoc(withPolicy(page.html, page.csp)))
      .catch((error) => {
        console.error('[MCP Apps] bridge failed', error)
        setFailed(true)
      })
    return () => {
      closed = true
      bridge.teardownResource({}).catch(() => {})
      bridge.close().catch(() => {})
    }
  }, [page, view])

  if (failed) {
    return <p className="app-view-error">This Skilder App could not be loaded (see the browser console).</p>
  }
  return (
    <div className={`app-view ${srcDoc ? '' : 'loading'} ${page?.prefers_border === false ? 'borderless' : ''}`}>
      <iframe
        ref={iframe}
        title={title}
        sandbox={SANDBOX}
        allow={buildAllowAttribute(page?.permissions)}
        srcDoc={srcDoc ?? undefined}
        style={{ height }}
      />
    </div>
  )
}
