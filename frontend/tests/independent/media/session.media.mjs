import assert from 'node:assert/strict';
import {
  closeSession,
  connectActor,
  openPair,
  pair,
  sendAndReceive,
} from './fixtures.mjs';

export default [
  {
    name: 'TC_5.2 exchanges real SAP chat and closes without feedback',
    async run(env) {
      const browser = await env.open('chromium');
      const supervisor = await connectActor(browser, env, 'SUPERVISOR_ADULT');
      const session = await pair(env, browser, 'CHAT', 'SAP', supervisor);
      await openPair(env, session, 'guest');
      const { caller, helper, path } = session;
      await sendAndReceive(caller, helper, 'Prova sintetica di chat');
      await sendAndReceive(helper, caller, 'Risposta sintetica');
      await closeSession(caller);
      await helper.page
        .getByText('Sessione terminata', { exact: true })
        .waitFor();
      await caller.page
        .getByRole('button', { name: 'Torna alla home' })
        .waitFor();
      const closed = await caller.request('GET', path);
      assert.equal(closed.status, 'TERMINATED');
      assert.equal(closed.feedbackRequired, undefined);
      assert.equal(
        await caller.page
          .getByRole('button', { name: 'Invia feedback' })
          .count(),
        0,
      );
    },
  },
  {
    name: 'TC_5.5 exchanges bidirectional relay audio and records rating four',
    async run(env) {
      const browser = await env.open('chromium');
      const supervisor = await connectActor(browser, env, 'SUPERVISOR_ADULT');
      const session = await pair(
        env,
        browser,
        'AUDIO',
        'CALLER_ADULT',
        supervisor,
      );
      await openPair(env, session, 'caller', true);
      const { caller, helper, path } = session;
      await Promise.all(
        [caller, helper].map(({ page }) =>
          page.waitForFunction(
            async () => {
              const stats = await globalThis.echoMediaStats();
              return stats.relay && stats.bytes > 0;
            },
            undefined,
            { timeout: 10_000 },
          ),
        ),
      );
      await closeSession(helper);
      await caller.page
        .getByRole('button', { name: 'Valutazione 4 su 5' })
        .click();
      await caller.page.getByRole('button', { name: 'Invia feedback' }).click();
      await caller.page
        .getByText('Feedback registrato.', { exact: true })
        .waitFor();
      assert.equal(
        (await caller.request('GET', path)).feedbackRequired,
        undefined,
      );
      for (const { page } of [caller, helper]) {
        await page.waitForFunction(async () => {
          const stats = await globalThis.echoMediaStats();
          return stats.closed && stats.microphoneStopped;
        });
      }
    },
  },
];
