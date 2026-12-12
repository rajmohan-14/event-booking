import { setupServer } from 'msw/node'

/** The MSW server for component and client tests. Each test adds the handlers it needs,
 * shaped exactly like the documented API (docs/frontend-api-guide.md). The running app
 * always talks to the real backend; this is only for isolated tests. */
export const server = setupServer()
