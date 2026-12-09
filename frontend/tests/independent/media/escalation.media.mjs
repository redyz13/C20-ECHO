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
    name: 'TC_6.2 reassigns a timed-out Supervisor and restores normal listening',
    async run(env) {
      const browser = await env.open('chromium');
      const first = await connectActor(browser, env, 'SUPERVISOR_ADULT');
      const second = await connectActor(browser, env, 'SUPERVISOR_ADULT_2');
      const session = await pair(env, browser, 'CHAT', 'CALLER_ADULT', first);
      await openPair(env, session, 'caller');
      const { caller, helper, assignment, path } = session;
      await sendAndReceive(caller, helper, 'Prima della procedura');
      const started = Date.now();
      await helper.page
        .getByRole('button', { name: 'Safe Escalation', exact: true })
        .click();
      const assigned = (actor) =>
        actor
          .request('GET', '/escalations/assignments/me')
          .then((cases) =>
            cases.find((entry) => entry.sessionId === assignment.sessionId),
          );
      let original;
      for (let attempt = 0; attempt < 12 && !original; attempt++) {
        original = await assigned(first);
        if (!original) await new Promise((resolve) => setTimeout(resolve, 250));
      }
      assert.equal(original?.status, 'PENDING_CONFIRMATION');
      await sendAndReceive(helper, caller, 'Durante la procedura');
      await caller.request('DELETE', path, undefined, { status: 409 });
      await helper.request('DELETE', path, undefined, { status: 409 });
      await second.page.goto(
        env.webOrigin + '/supervisor/reporting/escalation',
        { waitUntil: 'domcontentloaded' },
      );
      await second.page
        .getByRole('button', { name: 'Conferma presa in carico' })
        .click({ timeout: 26_000 });
      assert.ok(Date.now() - started < 30_000);
      assert.equal(await assigned(first), undefined);
      await second.page
        .getByRole('button', { name: 'Risolvi senza trasferimento' })
        .click();
      await second.page.getByText('Conclusa', { exact: true }).waitFor();
      await sendAndReceive(caller, helper, 'Dopo la procedura');
      await closeSession(helper);
      await caller.page
        .getByRole('button', { name: 'Valutazione 4 su 5' })
        .click();
      await caller.page.getByRole('button', { name: 'Invia feedback' }).click();
      await caller.page
        .getByText('Feedback registrato.', { exact: true })
        .waitFor();
    },
  },
  {
    name: 'IV_8_85bdfca1845392d0 preserves bidirectional audio during escalation',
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
      const { caller, helper, assignment } = session;
      async function audioAdvances() {
        await Promise.all(
          [caller, helper].map(async ({ page }) => {
            const before = await page.evaluate(
              async () => (await globalThis.echoMediaStats()).bytes,
            );
            await page.waitForFunction(
              async (minimum) => {
                const stats = await globalThis.echoMediaStats();
                return stats.relay && stats.bytes > minimum;
              },
              before,
              { timeout: 5000 },
            );
          }),
        );
      }
      await audioAdvances();
      await helper.page
        .getByRole('button', { name: 'Safe Escalation', exact: true })
        .click();
      await helper.page
        .getByText('Chiusura della sessione sospesa.', { exact: true })
        .waitFor();
      const escalationId = await supervisor
        .request('GET', '/escalations/assignments/me')
        .then(
          (cases) =>
            cases.find((entry) => entry.sessionId === assignment.sessionId)
              ?.escalationId,
        );
      assert.ok(escalationId);
      const path = '/escalations/' + escalationId;
      await supervisor.request('POST', path + '/confirmation');
      await audioAdvances();
      await supervisor.request('POST', path + '/resolution', {
        outcome: 'INTERNALLY_RESOLVED',
      });
      await audioAdvances();
      await closeSession(helper);
      await caller.page
        .getByRole('button', { name: 'Valutazione 4 su 5' })
        .click();
      await caller.page.getByRole('button', { name: 'Invia feedback' }).click();
      await caller.page
        .getByText('Feedback registrato.', { exact: true })
        .waitFor();
    },
  },
];
