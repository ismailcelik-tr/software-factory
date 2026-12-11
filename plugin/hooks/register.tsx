import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { BoardView, Card } from '../types'

const PANE = 'factory-board'
const TITLE = 'Software factory'
const BOARD_FILE = '.factory/board.json'
const POLL_MS = 3000
const MERGED_SHOWN = 5

// Lanes worth a row, in the order work moves through them.
const LANES: [string, string][] = [
  ['needs_you', 'Needs you'],
  ['review', 'Review'],
  ['building', 'Building'],
  ['proving', 'Proving'],
  ['approved', 'Approved'],
  ['waiting', 'Waiting for approval'],
  ['merged', 'Merged'],
]

const board = atom({ plugin: 'factory', key: 'board' } as const, null, { shape: 'board-1' })

let seen = ''

async function refresh($: EngineInterface): Promise<void> {
  let text = ''
  try {
    text = await $.fs.read(BOARD_FILE)
  } catch {
    text = ''
  }
  if (text === seen) {
    return
  }

  seen = text
  let view: BoardView | null = null
  try {
    const data = JSON.parse(text)
    view = { halted: data.halted ?? null, cards: Object.values(data.cards ?? {}) as Card[] }
  } catch {
    view = null
  }
  await update($, board, () => view)
}

function detail(card: Card): string {
  if (card.lane === 'review' && card.reviews) {
    const marks = Object.entries(card.reviews).map(([lens, r]) => `${lens} ${r.verdict === 'GREEN' ? 'ok' : 'changes'}`)
    return marks.join(' · ')
  }
  if (card.lane === 'merged' && card.merged) {
    return card.merged.slice(0, 7)
  }
  if (card.lane === 'building' && card.rounds?.length) {
    return `round ${card.rounds.length}`
  }
  return card.note ?? ''
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.command.register({ name: PANE, description: 'Show the software factory board beside the chat' })
    await refresh($)
    $.clock.every(POLL_MS, () => void refresh($))

    return next(e)
  })

  on('command.run', { command: PANE }, async $ => {
    await refresh($)
    await $.ui.open({ id: PANE, title: TITLE })

    return { text: 'Factory board opened.' }
  }).catch(() => ({ text: 'Could not open the factory board.' }))

  on('tool.call', { tool: 'Bash' }, async ($, e, next) => {
    const ran = await next(e)
    if (e.command.includes('cc-factory')) {
      await refresh($)
    }

    return ran
  }).catch(($, e, next) => next(e))

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const { Box, Text } = $.ui.resolve(e)
    const view = await read($, board)

    if (view === null) {
      return (
        <Box flexDirection="column">
          <Text dimColor>No factory board here yet.</Text>
          <Text dimColor>Run /factory:setup, then /factory:triage.</Text>
        </Box>
      )
    }

    const rows = LANES.map(([lane, label]) => {
      let cards = view.cards.filter(card => card.lane === lane).sort((a, b) => a.n - b.n)
      if (lane === 'merged') {
        cards = cards.slice(-MERGED_SHOWN)
      }
      return { lane, label, cards }
    }).filter(row => row.cards.length > 0)

    return (
      <Box flexDirection="column">
        {view.halted && <Text color="error" bold>STOPPED: {view.halted}</Text>}
        {rows.length === 0 && <Text dimColor>The board is empty: run /factory:triage.</Text>}
        {rows.map(row => (
          <Box flexDirection="column" marginTop={1}>
            <Text bold color={row.lane === 'needs_you' ? 'warning' : row.lane === 'merged' ? 'success' : undefined}>
              {row.label} ({row.cards.length})
            </Text>
            {row.cards.map(card => (
              <Text wrap="truncate-end">
                #{card.n} {card.title}
                <Text dimColor>  {detail(card)}</Text>
              </Text>
            ))}
          </Box>
        ))}
      </Box>
    )
  })
}
