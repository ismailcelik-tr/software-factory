import { expect, test } from 'claude-code/testing'

const PANE = {
  plugin: 'factory',
  component: 'Pane',
  requestId: 'factory-board',
  props: {
    title: 'Software factory',
    isFocused: false,
    bodyColumns: 60,
    placement: 'dock',
    scroll: { offset: 0, bodyRows: 30 },
    view: {},
  },
} as const

const BOARD = JSON.stringify({
  halted: null,
  cards: {
    '7': { n: 7, title: 'Two notes have the same ID after rm', lane: 'review', reviews: { correctness: { verdict: 'GREEN', sha: 'abc' } } },
    '35': { n: 35, title: 'Run the tests in GitHub Actions', lane: 'needs_you', note: 'a person should look first' },
    '1': { n: 1, title: 'Typo', lane: 'closed' },
  },
})

function engine(on: any, board: string | null) {
  on('command.register', () => ({ value: { command: 'factory-board' } }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('session.start', (_: unknown, e: { cwd: string }) => ({ cwd: e.cwd }))
  on('clock.every', () => ({ value: () => {} }))
  on('fs.read', () => (board === null ? { deny: 'ENOENT' } : { value: board }))
}

test('the board shows the lanes that hold work', async ($, on) => {
  engine(on, BOARD)
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  for (const surface of ['terminal', 'desktop', 'vscode'] as const) {
    const ui = await $.ui.mount({ ...PANE, surface })
    expect((await ui.find({ type: 'Text', text: /Needs you \(1\)/ }))?.text).toBe('Needs you (1)')
    expect(await ui.find({ type: 'Text', text: /#7 Two notes/ })).toBeTruthy()
    expect(await ui.find({ type: 'Text', text: /Typo/ })).toBeFalsy()
    await ui.unmount()
  }
})

test('a stopped line says so first', async ($, on) => {
  engine(on, JSON.stringify({ halted: 'main is red', cards: {} }))
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect((await ui.find({ type: 'Text', text: /STOPPED/ }))?.text).toBe('STOPPED: main is red')
  await ui.unmount()
})

test('a project without a factory gets a hint', async ($, on) => {
  engine(on, null)
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: /factory:setup/ })).toBeTruthy()
  await ui.unmount()
})
