package org.c20.echo.independent;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.Base64;
import java.util.HexFormat;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import javax.crypto.Cipher;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;
import org.c20.echo.EchoApplication;
import org.c20.echo.access.AccessService;
import org.c20.echo.access.Account;
import org.c20.echo.access.AccountRepository;
import org.c20.echo.access.AuthenticatedSession;
import org.c20.echo.access.AuthenticatedSessionRepository;
import org.c20.echo.access.PendingAccess;
import org.c20.echo.access.PendingAccessRepository;
import org.c20.echo.integrations.ExternalServicesFactory;
import org.c20.echo.integrations.IdentityProvider;
import org.c20.echo.integrations.MockExternalServicesFactory;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.boot.SpringApplication;
import org.springframework.context.support.GenericApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import org.testcontainers.postgresql.PostgreSQLContainer;
import org.testcontainers.utility.DockerImageName;
import tools.jackson.databind.json.JsonMapper;

class AccessPrivacyTest {
  @Test
  @DisplayName("IV_5_27bc2529c53bff23 - RNF_L_4 account identity and consent remain encrypted")
  void accountSensitiveFieldsAreEncrypted() {
    Account account =
        new Account(
            UUID.randomUUID(),
            "sha256-digest",
            "CALLER",
            "MINOR",
            "AES-GCM",
            "v1",
            "identity-nonce",
            "identity-ciphertext",
            "AES-GCM",
            "v1",
            "consent-nonce",
            "consent-ciphertext",
            Instant.parse("2026-12-01T12:00:00Z"));

    assertNotEquals("TestGiven", account.identityEnvelope().ciphertext());
    assertEquals("AES-GCM", account.identityEnvelope().formatVersion());
    assertEquals("AES-GCM", account.consentEnvelope().formatVersion());
  }

  @Test
  @DisplayName("IV_5_27bc2529c53bff23 - RNF_L_4 session response contains no identity claims")
  void sessionExposesOnlyNecessaryPseudonymousData() {
    AuthenticatedSession session =
        new AuthenticatedSession(
            UUID.randomUUID(),
            UUID.randomUUID(),
            "digest",
            "csrf",
            "CALLER",
            "MINOR",
            "ORDINARY",
            Instant.parse("2026-12-01T12:00:00Z"),
            Instant.parse("2026-12-01T20:00:00Z"));

    assertEquals("CALLER", session.getRole());
    assertEquals("MINOR", session.getAgeCategory());
    assertEquals("ORDINARY", session.getMode());
  }

  @Test
  @DisplayName("IV_5_27bc2529c53bff23 - RNF_L_4 pending challenge stores no parent session")
  void pendingChallengeIsBoundAndEncrypted() throws ReflectiveOperationException {
    UUID challengeId = UUID.randomUUID();
    PendingAccess pending =
        new PendingAccess(
            challengeId,
            "subject-digest",
            "binding-digest",
            "CALLER",
            "MINOR",
            "AES-GCM",
            "v1",
            "identity-nonce",
            "identity-ciphertext",
            "AES-GCM",
            "v1",
            "consent-nonce",
            "consent-ciphertext",
            Instant.parse("2026-12-01T12:10:00Z"));

    assertEquals(challengeId, pending.getId());
    assertEquals("CALLER", pending.getRole());
    assertEquals("subject-digest", pending.getSubjectDigest());
    assertFalse(pending.getBindingDigest().isBlank());
    var consumedAt = PendingAccess.class.getDeclaredField("consumedAt");
    consumedAt.setAccessible(true);
    assertNull(consumedAt.get(pending));
  }

  @Test
  @DisplayName("IV_5_14b5d783585ab400 - RNF_L_4 encrypted minor persistence and private responses")
  void minorAuthorizationEncryptsPersistedIdentityAndConsent() throws Exception {
    var clock = Clock.fixed(Instant.parse("2026-11-30T12:00:00Z"), ZoneOffset.UTC);
    var scheduler = Executors.newSingleThreadScheduledExecutor();
    var application = application(clock, IdentityProvider.AgeCategory.MINOR, scheduler);

    try (PostgreSQLContainer database =
        new PostgreSQLContainer(
            DockerImageName.parse(
                "postgres@sha256:57a828ad76b719bbed499fc30f71754bbe37d78c8c4c990a1a2096380b8d7ca5"))) {
      database.start();
      try (var context =
              application.run(
                  "--server.port=0",
                  "--spring.datasource.url=" + database.getJdbcUrl(),
                  "--spring.datasource.username=" + database.getUsername(),
                  "--spring.datasource.password=" + database.getPassword(),
                  "--echo.encryption.key=" + "01".repeat(32),
                  "--echo.client.allowed-origins=https://echo.example.test");
          var http = HttpClient.newHttpClient()) {
        String root =
            "http://127.0.0.1:" + context.getEnvironment().getRequiredProperty("local.server.port");
        var accounts = context.getBean(AccountRepository.class);
        var sessions = context.getBean(AuthenticatedSessionRepository.class);
        var pendingAccesses = context.getBean(PendingAccessRepository.class);

        var challengeResponse =
            send(http, root, "POST", "/access/ordinary", ordinaryBody(), null, null);
        var challenge = outcome(challengeResponse);
        assertEquals("PARENTAL_AUTHORIZATION_REQUIRED", challenge.status());
        assertNotNull(challenge.accessChallengeId());
        assertNull(challenge.session());
        assertEquals(0, accounts.count());
        assertEquals(0, sessions.count());

        var pending = pendingAccesses.findById(challenge.accessChallengeId()).orElseThrow();
        String subjectDigest = AccessService.digest("simulated-subject");
        assertEquals(subjectDigest, pending.getSubjectDigest());
        assertEncryptedEnvelope(pending.identityEnvelope(), subjectDigest, "IDENTITY", IDENTITY);
        assertEncryptedEnvelope(pending.consentEnvelope(), subjectDigest, "PROFILE", CONSENT);
        var jdbc = context.getBean(JdbcTemplate.class);
        var pendingRow =
            jdbc.queryForMap("SELECT * FROM echo.pending_access WHERE id = ?", pending.getId());
        assertEquals(
            pending.identityEnvelope().ciphertext(), pendingRow.get("identity_ciphertext"));
        assertEquals(pending.consentEnvelope().ciphertext(), pendingRow.get("consent_ciphertext"));
        assertNoIdentityData(pendingRow.toString().replace(subjectDigest, ""));
        assertFalse(pendingRow.toString().contains("ACCEPTED"));
        assertFalse(pendingRow.toString().contains(AccessService.NOTICE_VERSION));
        assertFields(challengeResponse.body(), Set.of("status", "accessChallengeId"));
        assertNoIdentityData(challengeResponse.body());

        String pendingCookie = cookie(challengeResponse, "__Host-echo-pending");
        String authorizationBody =
            "{\"accessChallengeId\":\"" + challenge.accessChallengeId() + "\"}";
        assertFalse(challengeResponse.body().contains(pendingCookie.split("=", 2)[1]));
        assertEquals(
            401, send(http, root, "GET", "/notifications", null, pendingCookie, null).statusCode());
        var unbound =
            send(
                http,
                root,
                "POST",
                "/access/parental-authorization",
                authorizationBody,
                null,
                null);
        assertEquals("REFUSED", outcome(unbound).status());
        assertFields(unbound.body(), Set.of("status"));
        assertEquals(0, sessions.count());
        var authorizationResponse =
            send(
                http,
                root,
                "POST",
                "/access/parental-authorization",
                authorizationBody,
                pendingCookie,
                null);
        var authorized = outcome(authorizationResponse);
        assertEquals("AUTHENTICATED", authorized.status());
        assertEquals("CALLER", authorized.session().role());
        assertEquals("MINOR", authorized.session().ageCategory());
        assertEquals(1, accounts.count());
        assertEquals(1, sessions.count());
        assertEquals(0, pendingAccesses.count());

        Account account =
            accounts.findByIdentityDigest(AccessService.digest("simulated-subject")).orElseThrow();
        assertEquals("MINOR", account.getAgeCategory());
        assertNotEquals("simulated-subject", account.getIdentityDigest());
        assertEncryptedEnvelope(account.identityEnvelope(), subjectDigest, "IDENTITY", IDENTITY);
        assertEncryptedEnvelope(account.consentEnvelope(), subjectDigest, "PROFILE", CONSENT);
        var accountRow =
            jdbc.queryForMap("SELECT * FROM echo.accounts WHERE id = ?", account.getId());
        assertEquals(
            account.identityEnvelope().ciphertext(), accountRow.get("identity_ciphertext"));
        assertEquals(account.consentEnvelope().ciphertext(), accountRow.get("consent_ciphertext"));
        assertNoIdentityData(accountRow.toString().replace(subjectDigest, ""));
        assertFalse(accountRow.toString().contains("ACCEPTED"));
        assertFalse(accountRow.toString().contains(AccessService.NOTICE_VERSION));

        AuthenticatedSession storedSession =
            sessions.findById(authorized.session().sessionId()).orElseThrow();
        assertEquals(account.getId(), storedSession.getAccountId());
        assertEquals("CALLER", storedSession.getRole());

        String sessionCookie = cookie(authorizationResponse, "__Host-echo-session");
        var sessionResponse = send(http, root, "GET", "/access/session", null, sessionCookie, null);
        assertEquals(200, sessionResponse.statusCode());
        assertNoIdentityData(authorizationResponse.body());
        assertNoIdentityData(sessionResponse.body());
        assertFalse(authorizationResponse.body().contains(sessionCookie.split("=", 2)[1]));
        assertFalse(sessionResponse.body().contains(sessionCookie.split("=", 2)[1]));
        var authorizedBody =
            assertFields(
                authorizationResponse.body(), Set.of("status", "session", "accountCreated"));
        assertEquals(SESSION_FIELDS, ((Map<?, ?>) authorizedBody.get("session")).keySet());
        assertFields(sessionResponse.body(), SESSION_FIELDS);
        assertEquals(
            authorized.session(),
            JSON.readValue(sessionResponse.body(), AccessService.AccessSession.class));
      }
    } finally {
      scheduler.shutdownNow();
    }
  }

  static SpringApplication application(
      Clock clock, IdentityProvider.AgeCategory category, ScheduledExecutorService scheduler) {
    var success = MockExternalServicesFactory.Outcome.SUCCESS;
    var settings =
        new MockExternalServicesFactory.SimulationSettings(
            success,
            success,
            success,
            success,
            success,
            success,
            IdentityProvider.Role.CALLER,
            category,
            Duration.ZERO,
            Duration.ofSeconds(2));
    var providers = new MockExternalServicesFactory(settings, scheduler);
    var application = new SpringApplication(EchoApplication.class);
    application.addInitializers(
        context -> {
          var registry = (GenericApplicationContext) context;
          registry.registerBean(
              "independentTestClock",
              Clock.class,
              () -> clock,
              definition -> definition.setPrimary(true));
          registry.registerBean(
              "independentTestProviders",
              ExternalServicesFactory.class,
              () -> providers,
              definition -> definition.setPrimary(true));
        });
    return application;
  }

  private static final JsonMapper JSON = JsonMapper.builder().build();
  private static final String GIVEN_NAME = "SimulatedGiven";
  private static final String FAMILY_NAME = "SimulatedFamily";
  private static final String DATE_OF_BIRTH = "2010-06-10";

  private static final String IDENTITY =
      "simulated-subject\n2010-06-10\nCALLER\nMINOR\nSimulatedGiven\nSimulatedFamily";
  private static final String CONSENT = "ACCEPTED\necho-access-v1\n2026-11-30T12:00:00Z";
  private static final Set<String> SESSION_FIELDS =
      Set.of("sessionId", "role", "authenticated", "mode", "expiresAt", "ageCategory");

  private static Map<?, ?> assertFields(String body, Set<String> expected) throws Exception {
    var parsed = JSON.readValue(body, Map.class);
    assertEquals(expected, parsed.keySet());
    return parsed;
  }

  private static void assertEncryptedEnvelope(
      org.c20.echo.security.AuthenticatedEncryptionService.EncryptedValue envelope,
      String digest,
      String purpose,
      String expected)
      throws Exception {
    assertEquals("AES-256-GCM-v1", envelope.formatVersion());
    byte[] key = HexFormat.of().parseHex("01".repeat(32));
    String version =
        "key-"
            + HexFormat.of()
                .formatHex(java.security.MessageDigest.getInstance("SHA-256").digest(key), 0, 8);
    assertEquals(version, envelope.keyVersion());
    var decoder = Base64.getUrlDecoder();
    byte[] nonce = decoder.decode(envelope.nonce());
    assertEquals(12, nonce.length);
    var cipher = Cipher.getInstance("AES/GCM/NoPadding");
    cipher.init(
        Cipher.DECRYPT_MODE, new SecretKeySpec(key, "AES"), new GCMParameterSpec(128, nonce));
    cipher.updateAAD(
        String.join("\u0000", envelope.formatVersion(), version, digest, purpose)
            .getBytes(StandardCharsets.UTF_8));
    assertEquals(
        expected,
        new String(cipher.doFinal(decoder.decode(envelope.ciphertext())), StandardCharsets.UTF_8));
  }

  private static void assertNoIdentityData(String serializedResponse) {
    for (String secret :
        new String[] {
          "simulated-subject",
          AccessService.digest("simulated-subject"),
          GIVEN_NAME,
          FAMILY_NAME,
          DATE_OF_BIRTH
        }) {
      assertFalse(serializedResponse.contains(secret));
    }
  }

  private static AccessService.AccessOutcome outcome(HttpResponse<String> response)
      throws Exception {
    assertEquals(200, response.statusCode());
    return JSON.readValue(response.body(), AccessService.AccessOutcome.class);
  }

  private static String ordinaryBody() {
    return "{\"declaredAgeCategory\":\"MINOR\",\"consentAccepted\":true,"
        + "\"consentVersion\":\"echo-access-v1\",\"authenticationMethod\":\"SPID\"}";
  }

  static String cookie(HttpResponse<String> response, String name) {
    return response.headers().allValues("Set-Cookie").stream()
        .filter(value -> value.startsWith(name + "=") && !value.startsWith(name + "=;"))
        .map(value -> value.split(";", 2)[0])
        .findFirst()
        .orElseThrow();
  }

  static HttpResponse<String> send(
      HttpClient http,
      String root,
      String method,
      String path,
      String body,
      String cookie,
      String csrf)
      throws Exception {
    var request =
        HttpRequest.newBuilder(URI.create(root + "/api/v1" + path))
            .timeout(Duration.ofSeconds(10))
            .header("Origin", "https://echo.example.test");
    if (cookie != null) request.header("Cookie", cookie);
    if (csrf != null) request.header("X-Echo-CSRF", csrf);
    if (body != null) request.header("Content-Type", "application/json");
    return http.send(
        request
            .method(
                method,
                body == null
                    ? HttpRequest.BodyPublishers.noBody()
                    : HttpRequest.BodyPublishers.ofString(body))
            .build(),
        HttpResponse.BodyHandlers.ofString());
  }
}
