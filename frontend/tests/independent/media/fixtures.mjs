import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';

const days = [
  'MONDAY',
  'TUESDAY',
  'WEDNESDAY',
  'THURSDAY',
  'FRIDAY',
  'SATURDAY',
  'SUNDAY',
];

export async function connectActor(browser, env, identity) {
  const context = await browser.newContext();
  let csrf;
  async function request(method, path, body, options = {}) {
    const response = await context.request.fetch(
      env.apiOrigin + '/api/v1' + path,
      {
        method,
        data: body,
        headers: {
          Origin: env.webOrigin,
          ...(csrf ? { 'X-Echo-CSRF': csrf } : {}),
          ...options.headers,
        },
      },
    );
    csrf = response.headers()['x-echo-csrf'] ?? csrf;
    assert.equal(
      response.status(),
      options.status ?? 200,
      method + ' ' + path + ' HTTP status',
    );
    return response.status() === 204 ? undefined : response.json();
  }

  const { noticeVersion } = await request('GET', '/access/information');
  if (identity === 'SAP') {
    await request('POST', '/sap/installations', undefined, { status: 204 });
    await request(
      'POST',
      '/sap/admissions',
      {
        declaredAgeCategory: 'AGE_14_TO_17',
        parentInvolvementProblematic: true,
        consentAccepted: true,
        consentVersion: noticeVersion,
      },
      {
        status: 201,
        headers: {
          'Idempotency-Key': randomUUID(),
          'X-Echo-SAP-Bound': 'true',
        },
      },
    );
  } else {
    await request('POST', '/access/ordinary', {
      declaredAgeCategory: 'ADULT',
      consentAccepted: true,
      consentVersion: noticeVersion,
      authenticationMethod: 'SPID',
      demoIdentity: identity,
      ...(identity.startsWith('CALLER') ? {} : { entityCode: 'ECHO-PARTNER' }),
    });
  }
  const access = await request('GET', '/access/session');
  const page = await context.newPage();
  await page.addInitScript(() => {
    const peers = [];
    globalThis.echoMediaStats = async () => {
      const current = peers.at(-1);
      if (!current) return {};
      const stats = await current.getStats();
      const pairs = [...stats.values()].filter(
        (row) => row.type === 'candidate-pair' && row.state === 'succeeded',
      );
      return {
        relay: pairs.some(
          (pair) => stats.get(pair.localCandidateId)?.candidateType === 'relay',
        ),
        microphoneStopped: current
          .getSenders()
          .every((sender) => sender.track?.readyState !== 'live'),
        closed: current.connectionState === 'closed',
        bytes: [...stats.values()]
          .filter((row) => row.type === 'inbound-rtp' && row.kind === 'audio')
          .reduce((total, row) => total + row.bytesReceived, 0),
      };
    };
    globalThis.RTCPeerConnection = new Proxy(globalThis.RTCPeerConnection, {
      construct(target, args) {
        const peer = Reflect.construct(target, args);
        peers.push(peer);
        return peer;
      },
    });
  });
  return { context, request, access, page };
}

export async function pair(env, browser, channel, callerIdentity, supervisor) {
  const helper = await connectActor(browser, env, 'HELPER_ADULT');
  const caller = await connectActor(browser, env, callerIdentity);
  const { items: helpers } = await supervisor.request('GET', '/helpers');
  assert.equal(helpers.length > 0, true, 'A registered helper is available');
  const { helperId } =
    helpers.find((entry) => entry.helperId === helper.access.accountId) ??
    helpers[0];
  const base = '/helpers/' + helperId + '/qualifications';
  await supervisor.request('PUT', base, {
    items: [{ code: 'ANXIETY', active: true, acceptsMinorCallers: true }],
  });
  await supervisor.request('POST', base + '/verification', {
    qualificationCode: 'ANXIETY',
  });
  await helper.request('PUT', '/helpers/me/availability', {
    slots: days.map((dayOfWeek) => ({
      dayOfWeek,
      startTime: '00:00:00',
      endTime: '23:59:59',
      timeZone: 'UTC',
    })),
  });
  await caller.request(
    'POST',
    '/listening/requests',
    { categoryIds: ['ANXIETY'], desiredChannel: channel },
    { status: 201 },
  );
  const proposals = await helper.request('GET', '/matching/proposals');
  assert.equal(
    proposals.length > 0,
    true,
    'The Helper receives a real proposal',
  );
  const assignment = await helper.request(
    'POST',
    '/matching/proposals/' + proposals[0].proposalId + '/acceptance',
  );
  const path = '/sessions/' + assignment.sessionId;
  return { caller, helper, assignment, path };
}

export async function openPair(env, pair, callerRole, audio = false) {
  const { caller, helper, assignment } = pair;
  await Promise.all(
    [
      [caller, callerRole],
      [helper, 'helper'],
    ].map(async ([actor, role]) => {
      if (audio) {
        await actor.context.grantPermissions(['microphone']);
        await actor.page.addInitScript(() => {
          // The runner has no physical microphone. Feed a synthetic source into the
          // browser's real MediaStream, ICE and RTP stack.
          const original = navigator.mediaDevices.getUserMedia.bind(
            navigator.mediaDevices,
          );
          navigator.mediaDevices.getUserMedia = async (constraints) => {
            if (!constraints.audio || constraints.video)
              return original(constraints);
            const audio = new AudioContext();
            const destination = audio.createMediaStreamDestination();
            const tone = audio.createOscillator();
            const gain = audio.createGain();
            tone.frequency.value = 440;
            gain.gain.value = 0.05;
            tone.connect(gain).connect(destination);
            await audio.resume();
            tone.start();
            const track = destination.stream.getAudioTracks()[0];
            const stop = track.stop.bind(track);
            track.stop = () => {
              stop();
              tone.stop();
              void audio.close();
            };
            return destination.stream;
          };
        });
      }
      await actor.page.goto(
        env.webOrigin +
          '/' +
          role +
          '/session/?sessionId=' +
          assignment.sessionId,
        {
          waitUntil: 'domcontentloaded',
        },
      );
      if (audio)
        await actor.page
          .getByRole('button', { name: 'Attiva microfono' })
          .click();
      await actor.page
        .getByText('Connessione attiva', { exact: true })
        .waitFor({ timeout: 14_000 });
    }),
  );
}

export async function sendAndReceive(sender, recipient, message) {
  await sender.page.getByRole('textbox', { name: 'Messaggio' }).fill(message);
  await sender.page.getByRole('button', { name: 'Invia', exact: true }).click();
  await recipient.page
    .getByText(message, { exact: true })
    .waitFor({ timeout: 5000 });
}

export async function closeSession(actor) {
  await actor.page.getByRole('button', { name: 'Termina sessione' }).click();
  await actor.page.getByRole('button', { name: 'Conferma chiusura' }).click();
}
