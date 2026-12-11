export type Review = { verdict: string; sha: string }

export type Card = {
  n: number
  title: string
  lane: string
  note?: string
  rounds?: { n: number }[]
  reviews?: Record<string, Review>
  merged?: string
}

export type BoardView = { halted: string | null; cards: Card[] }

declare module 'claude-code' {
  interface PluginState {
    factory: { board: Shaped<BoardView | null> }
  }
}
