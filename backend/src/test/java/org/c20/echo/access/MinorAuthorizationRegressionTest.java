package org.c20.echo.access;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneOffset;
import java.util.UUID;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import org.c20.echo.EchoApplication;
import org.c20.echo.integrations.ExternalServicesFactory;
import org.c20.echo.integrations.IdentityProvider;
import org.c20.echo.integrations.MockExternalServicesFactory;
import org.c20.echo.security.AuthenticatedEncryptionService;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.boot.SpringApplication;
import org.springframework.context.support.GenericApplicationContext;
import org.springframework.transaction.PlatformTransactionManager;
import org.testcontainers.postgresql.PostgreSQLContainer;
import org.testcontainers.utility.DockerImageName;
import tools.jackson.databind.json.JsonMapper;

class MinorAuthorizationRegressionTest {
  private static final Clock CLOCK =
      Clock.fixed(Instant.parse("2026-11-30T12:00:00Z"), ZoneOffset.UTC);
  private static final String SUBJECT = "synthetic-minor-03";
  private static final String DIGEST = AccessService.digest(SUBJECT);

  // Supplemental application regression for the TC_2.4 and TC_2.9 backend flows.
  @Test
  @DisplayName("TC_2.4 and TC_2.9 - simulated consent creates and reuses a minor account")
  void parentalAuthorizationCreatesThenReusesOnlyTheMinorAccount() {
    try (PostgreSQLContainer database =
        new PostgreSQLContainer(
            DockerImageName.parse(
                "postgres@sha256:57a828ad76b719bbed499fc30f71754bbe37d78c8c4c990a1a2096380b8d7ca5"))) {
      database.start();
      try (var context =
          SpringApplication.run(
              EchoApplication.class,
              "--server.port=0",
              "--spring.datasource.url=" + database.getJdbcUrl(),
              "--spring.datasource.username=" + database.getUsername(),
              "--spring.datasource.password=" + database.getPassword(),
              "--echo.encryption.key=" + "01".repeat(32),
              "--echo.client.allowed-origins=https://echo.example.test")) {
        var accounts = context.getBean(AccountRepository.class);
        var sessions = context.getBean(AuthenticatedSessionRepository.class);
        var pending = context.getBean(PendingAccessRepository.class);
        var provider = mock(IdentityProvider.class);
        var factory = mock(ExternalServicesFactory.class);
        when(factory.identityProvider()).thenReturn(provider);
        var identities = new VerifiedIdentityService(factory, CLOCK);
        var identity =
            new IdentityProvider.AuthenticationResult(
                true,
                SUBJECT,
                IdentityProvider.Role.CALLER,
                IdentityProvider.AgeCategory.MINOR,
                LocalDate.of(2010, 6, 10),
                "TestGiven03",
                "TestFamily03");
        when(provider.authenticate()).thenReturn(CompletableFuture.completedFuture(identity));
        when(provider.verifyParentalAuthorization(DIGEST))
            .thenReturn(
                CompletableFuture.completedFuture(
                    new IdentityProvider.ParentalAuthorizationResult(true)));
        var service =
            new AccessService(
                accounts,
                sessions,
                pending,
                identities,
                context.getBeanProvider(AuthenticatedEncryptionService.class),
                CLOCK,
                context.getBean(PlatformTransactionManager.class));

        var firstChallenge = challenge(service);
        assertEquals(0, accounts.count());
        assertEquals(0, sessions.count());
        assertEquals(
            "EXPIRED",
            service
                .requestParentalAuthorization(
                    firstChallenge.outcome().accessChallengeId(), "wrong-binding")
                .toCompletableFuture()
                .join()
                .outcome()
                .status());
        assertEquals(0, sessions.count());
        verify(provider, never()).verifyParentalAuthorization(DIGEST);
        var first = authorize(service, firstChallenge);
        assertSession(service, first, true);
        assertEquals(1, accounts.count());
        assertEquals(1, sessions.count());
        var account = accounts.findByIdentityDigest(DIGEST).orElseThrow();
        assertEquals("MINOR", account.getAgeCategory());
        assertEquals(
            account.getId(),
            sessions.findById(first.outcome().session().sessionId()).orElseThrow().getAccountId());
        assertTrue(pending.findById(firstChallenge.outcome().accessChallengeId()).isEmpty());
        assertEquals("EXPIRED", authorize(service, firstChallenge).outcome().status());
        assertEquals(1, sessions.count());

        var secondChallenge = challenge(service);
        assertEquals(1, accounts.count());
        assertEquals(1, sessions.count());
        var second = authorize(service, secondChallenge);
        assertSession(service, second, false);
        assertEquals(1, accounts.count());
        assertEquals(2, sessions.count());
        assertEquals(
            account.getId(),
            sessions.findById(second.outcome().session().sessionId()).orElseThrow().getAccountId());
        assertNotEquals(
            first.outcome().session().sessionId(), second.outcome().session().sessionId());
        assertNotEquals(first.sessionToken(), second.sessionToken());
        verify(provider, times(2)).verifyParentalAuthorization(DIGEST);
      }
    }
  }

  private static AccessService.AccessResult challenge(AccessService service) {
    var result =
        service
            .startOrdinaryAccess("MINOR", true, AccessService.NOTICE_VERSION, "SPID")
            .toCompletableFuture()
            .join();
    assertEquals("PARENTAL_AUTHORIZATION_REQUIRED", result.outcome().status());
    assertNotNull(result.outcome().accessChallengeId());
    assertNotNull(result.pendingBinding());
    assertNull(result.outcome().session());
    assertNull(result.sessionToken());
    assertNull(result.outcome().accountCreated());
    return result;
  }

  private static AccessService.AccessResult authorize(
      AccessService service, AccessService.AccessResult challenge) {
    return service
        .requestParentalAuthorization(
            challenge.outcome().accessChallengeId(), challenge.pendingBinding())
        .toCompletableFuture()
        .join();
  }

  private static void assertSession(
      AccessService service, AccessService.AccessResult result, boolean created) {
    assertEquals("AUTHENTICATED", result.outcome().status());
    assertEquals(Boolean.valueOf(created), result.outcome().accountCreated());
    assertNull(result.outcome().accessChallengeId());
    assertNull(result.pendingBinding());
    assertNotNull(result.sessionToken());
    var session = result.outcome().session();
    assertNotNull(session);
    assertEquals("CALLER", session.role());
    assertEquals("MINOR", session.ageCategory());
    assertEquals("ORDINARY", session.mode());
    assertTrue(session.authenticated());
    assertEquals(session, service.session(session.sessionId()));
    var outcome = result.outcome().toString();
    assertFalse(outcome.contains(SUBJECT));
    assertFalse(outcome.contains("TestGiven03"));
    assertFalse(outcome.contains("TestFamily03"));
    assertFalse(outcome.contains(DIGEST));
  }

  // The concrete mock must not authorize a different synthetic identity.
  @Test
  void simulatedParentalAuthorizationIsSubjectBound() throws Exception {
    var success = MockExternalServicesFactory.Outcome.SUCCESS;
    var negative = MockExternalServicesFactory.Outcome.NEGATIVE;
    var scheduler = Executors.newSingleThreadScheduledExecutor();
    try {
      for (var parental : new MockExternalServicesFactory.Outcome[] {success, negative}) {
        var settings =
            new MockExternalServicesFactory.SimulationSettings(
                success,
                parental,
                success,
                success,
                success,
                success,
                IdentityProvider.Role.CALLER,
                IdentityProvider.AgeCategory.MINOR,
                Duration.ZERO,
                Duration.ofSeconds(2));
        var provider = new MockExternalServicesFactory(settings, scheduler).identityProvider();
        var identity = provider.authenticate().toCompletableFuture().get(3, TimeUnit.SECONDS);
        assertTrue(identity.authenticated());
        assertEquals(
            parental == success,
            provider
                .verifyParentalAuthorization(AccessService.digest(identity.subjectReference()))
                .toCompletableFuture()
                .get(3, TimeUnit.SECONDS)
                .authorized());
        assertFalse(
            provider
                .verifyParentalAuthorization(AccessService.digest("other-synthetic-minor"))
                .toCompletableFuture()
                .get(3, TimeUnit.SECONDS)
                .authorized());
        assertFalse(
            provider
                .verifyParentalAuthorization("")
                .toCompletableFuture()
                .get(3, TimeUnit.SECONDS)
                .authorized());
      }
    } finally {
      scheduler.shutdownNow();
    }
  }

  @Test
  @DisplayName(
      "TC_1.2, TC_2.4, TC_2.9 and RF_GA_5 - canonical access through REST and security filters")
  void canonicalAccessAndRevocationThroughHttp() throws Exception {
    var provider = mock(IdentityProvider.class);
    var factory = mock(ExternalServicesFactory.class);
    when(factory.identityProvider()).thenReturn(provider);
    var app = new SpringApplication(EchoApplication.class);
    app.addInitializers(
        context -> {
          var registry = (GenericApplicationContext) context;
          registry.registerBean(
              "canonicalTestClock",
              Clock.class,
              () -> CLOCK,
              definition -> definition.setPrimary(true));
          registry.registerBean(
              "canonicalTestProviders",
              ExternalServicesFactory.class,
              () -> factory,
              definition -> definition.setPrimary(true));
        });
    try (PostgreSQLContainer database =
        new PostgreSQLContainer(
            DockerImageName.parse(
                "postgres@sha256:57a828ad76b719bbed499fc30f71754bbe37d78c8c4c990a1a2096380b8d7ca5"))) {
      database.start();
      try (var context =
              app.run(
                  "--server.port=0",
                  "--spring.datasource.url=" + database.getJdbcUrl(),
                  "--spring.datasource.username=" + database.getUsername(),
                  "--spring.datasource.password=" + database.getPassword(),
                  "--echo.encryption.key=" + "01".repeat(32),
                  "--echo.client.allowed-origins=https://echo.example.test");
          var http = HttpClient.newHttpClient()) {
        var root =
            "http://127.0.0.1:" + context.getEnvironment().getRequiredProperty("local.server.port");
        var accounts = context.getBean(AccountRepository.class);
        var sessions = context.getBean(AuthenticatedSessionRepository.class);
        var pending = context.getBean(PendingAccessRepository.class);
        assertEquals(CLOCK, context.getBean(Clock.class));
        var identities = context.getBean(VerifiedIdentityService.class);
        var under14 =
            new IdentityProvider.AuthenticationResult(
                true,
                "synthetic-under14",
                IdentityProvider.Role.CALLER,
                IdentityProvider.AgeCategory.UNDER_14,
                LocalDate.of(2013, 1, 1),
                "TestGiven",
                "TestFamily");
        when(provider.authenticate()).thenReturn(CompletableFuture.completedFuture(under14));
        var verified = identities.authenticate().toCompletableFuture().join();
        assertEquals(LocalDate.of(2013, 1, 1), verified.dateOfBirth());
        assertEquals(IdentityProvider.AgeCategory.UNDER_14, verified.ageCategory());
        // A claimed adult must be refused after real server-side calculation, not just by the
        // questionnaire.
        var refused =
            send(http, root, "POST", "/access/ordinary", ordinaryBody("ADULT"), null, null);
        assertEquals("REFUSED", outcome(refused).status());
        assertNull(outcome(refused).session());
        assertEquals(0, accounts.count());
        assertEquals(0, sessions.count());
        assertEquals(0, pending.count());
        verify(provider, times(2)).authenticate();
        verify(provider, never())
            .verifyParentalAuthorization(org.mockito.ArgumentMatchers.anyString());
        // A contradictory age band must not replace the calculated age.
        when(provider.authenticate())
            .thenReturn(
                CompletableFuture.completedFuture(
                    new IdentityProvider.AuthenticationResult(
                        true,
                        "synthetic-under14",
                        IdentityProvider.Role.CALLER,
                        IdentityProvider.AgeCategory.ADULT,
                        LocalDate.of(2013, 1, 1),
                        "TestGiven",
                        "TestFamily")));
        assertEquals(
            503,
            send(http, root, "POST", "/access/ordinary", ordinaryBody("ADULT"), null, null)
                .statusCode());
        assertEquals(0, accounts.count());
        assertEquals(0, sessions.count());

        var identity =
            new IdentityProvider.AuthenticationResult(
                true,
                SUBJECT,
                IdentityProvider.Role.CALLER,
                IdentityProvider.AgeCategory.MINOR,
                LocalDate.of(2010, 6, 10),
                "TestGiven03",
                "TestFamily03");
        when(provider.authenticate()).thenReturn(CompletableFuture.completedFuture(identity));
        when(provider.verifyParentalAuthorization(DIGEST))
            .thenReturn(
                CompletableFuture.completedFuture(
                    new IdentityProvider.ParentalAuthorizationResult(true)));
        UUID accountId = null;
        String previousToken = null;
        for (boolean created : new boolean[] {true, false}) {
          var challenge =
              send(http, root, "POST", "/access/ordinary", ordinaryBody("MINOR"), null, null);
          var challengeOutcome = outcome(challenge);
          assertEquals("PARENTAL_AUTHORIZATION_REQUIRED", challengeOutcome.status());
          assertNotNull(challengeOutcome.accessChallengeId());
          assertNull(challengeOutcome.session());
          assertNull(challengeOutcome.accountCreated());
          String binding = cookie(challenge, "__Host-echo-pending");
          String request =
              "{\"accessChallengeId\":\"" + challengeOutcome.accessChallengeId() + "\"}";
          assertEquals(
              401, send(http, root, "GET", "/notifications", null, binding, null).statusCode());
          assertEquals(
              "REFUSED",
              outcome(
                      send(
                          http,
                          root,
                          "POST",
                          "/access/parental-authorization",
                          request,
                          null,
                          null))
                  .status());
          assertEquals(
              "EXPIRED",
              outcome(
                      send(
                          http,
                          root,
                          "POST",
                          "/access/parental-authorization",
                          request,
                          "__Host-echo-pending=wrong",
                          null))
                  .status());
          assertEquals(created ? 0 : 1, accounts.count());
          var admitted =
              send(http, root, "POST", "/access/parental-authorization", request, binding, null);
          var result = outcome(admitted);
          assertEquals("AUTHENTICATED", result.status());
          assertEquals(Boolean.valueOf(created), result.accountCreated());
          assertNull(result.accessChallengeId());
          assertNotNull(result.session());
          assertEquals("MINOR", result.session().ageCategory());
          assertEquals("CALLER", result.session().role());
          assertEquals("ORDINARY", result.session().mode());
          assertTrue(result.session().authenticated());
          assertEquals(1, accounts.count());
          var account = accounts.findByIdentityDigest(DIGEST).orElseThrow();
          if (created) accountId = account.getId();
          assertEquals(accountId, account.getId());
          assertEquals(
              accountId,
              sessions.findById(result.session().sessionId()).orElseThrow().getAccountId());
          String token = cookie(admitted, "__Host-echo-session");
          assertNotEquals(previousToken, token);
          previousToken = token;
          assertTrue(
              admitted.headers().allValues("Set-Cookie").stream()
                  .anyMatch(
                      value ->
                          value.startsWith(token + ";")
                              && value.contains("HttpOnly")
                              && value.contains("Secure")
                              && value.contains("SameSite=Lax")
                              && !value.contains("Domain=")));
          for (String secret : new String[] {SUBJECT, DIGEST, "TestGiven03", "TestFamily03"}) {
            assertFalse(admitted.body().contains(secret));
          }
          assertFalse(admitted.body().contains(token.substring(token.indexOf('=') + 1)));
          assertEquals(
              "EXPIRED",
              outcome(
                      send(
                          http,
                          root,
                          "POST",
                          "/access/parental-authorization",
                          request,
                          binding,
                          null))
                  .status());
          assertEquals(
              200, send(http, root, "GET", "/access/session", null, token, null).statusCode());
          assertEquals(
              200, send(http, root, "GET", "/notifications", null, token, null).statusCode());
          assertEquals(
              403, send(http, root, "GET", "/supervisor/helpers", null, token, null).statusCode());
          assertEquals(
              401, send(http, root, "GET", "/notifications", null, null, null).statusCode());
          String csrf = admitted.headers().firstValue("X-Echo-CSRF").orElseThrow();
          assertEquals(
              403, send(http, root, "DELETE", "/access/session", null, token, null).statusCode());
          var logout = send(http, root, "DELETE", "/access/session", null, token, csrf);
          assertEquals(204, logout.statusCode());
          assertTrue(
              logout.headers().allValues("Set-Cookie").stream()
                  .anyMatch(
                      value ->
                          value.startsWith("__Host-echo-session=;")
                              && value.contains("Max-Age=0")));
          assertNotNull(
              sessions.findById(result.session().sessionId()).orElseThrow().getRevokedAt());
          assertEquals(
              401, send(http, root, "GET", "/access/session", null, token, null).statusCode());
          assertEquals(
              401, send(http, root, "GET", "/notifications", null, token, null).statusCode());
        }
        verify(provider, times(2)).verifyParentalAuthorization(DIGEST);
        assertEquals(1, accounts.count());
        assertEquals(2, sessions.count());
        assertEquals(0, pending.count());
      }
    }
  }

  private static final JsonMapper JSON = JsonMapper.builder().build();

  private static AccessService.AccessOutcome outcome(HttpResponse<String> response) {
    assertEquals(200, response.statusCode());
    return JSON.readValue(response.body(), AccessService.AccessOutcome.class);
  }

  private static String ordinaryBody(String category) {
    return "{\"declaredAgeCategory\":\""
        + category
        + "\",\"consentAccepted\":true,"
        + "\"consentVersion\":\"echo-access-v1\",\"authenticationMethod\":\"SPID\"}";
  }

  private static String cookie(HttpResponse<String> response, String name) {
    return response.headers().allValues("Set-Cookie").stream()
        .filter(value -> value.startsWith(name + "=") && !value.startsWith(name + "=;"))
        .map(value -> value.split(";", 2)[0])
        .findFirst()
        .orElseThrow();
  }

  private static HttpResponse<String> send(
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
