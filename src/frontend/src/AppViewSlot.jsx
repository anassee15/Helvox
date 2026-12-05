// Where an MCP Apps view goes in an answer. The view's code (the MCP Apps bridge) is
// large, so it loads on demand; this slot shows that it is loading, and says so if
// it fails, instead of showing nothing. After a dependency update, the dev server can
// refuse the old chunk ("Outdated Optimize Dep"): reloading the page fixes it.
import { Component, lazy, Suspense } from 'react'

const McpAppView = lazy(() => import('./McpAppView.jsx'))

class Boundary extends Component {
  state = { error: null }

  static getDerivedStateFromError(error) {
    return { error }
  }

  componentDidCatch(error) {
    console.error('[MCP Apps] view failed to load', error)
  }

  render() {
    if (!this.state.error) return this.props.children
    return (
      <p className="app-view-error">
        This Skilder App could not be loaded.{' '}
        <button type="button" className="link-btn" onClick={() => window.location.reload()}>
          Reload the page
        </button>
      </p>
    )
  }
}

export default function AppViewSlot(props) {
  return (
    <Boundary>
      <Suspense fallback={<p className="app-view-pending">Loading the Skilder App…</p>}>
        <McpAppView {...props} />
      </Suspense>
    </Boundary>
  )
}
