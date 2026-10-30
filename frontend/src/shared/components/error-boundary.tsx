import { Component, type ErrorInfo, type ReactNode } from 'react'

type Props = { fallback: (reset: () => void, error: Error) => ReactNode; children: ReactNode; resetKey?: unknown }
type State = { error: Error | null }

/** Contains a crash to one screen/widget instead of blanking the whole app. Resets when `resetKey` changes. */
export class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null }

  static getDerivedStateFromError(error: Error): State {
    return { error }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('[ui] render error', error, info.componentStack)
  }

  componentDidUpdate(prev: Props) {
    if (this.state.error && prev.resetKey !== this.props.resetKey) this.setState({ error: null })
  }

  reset = () => this.setState({ error: null })

  render() {
    return this.state.error ? this.props.fallback(this.reset, this.state.error) : this.props.children
  }
}
