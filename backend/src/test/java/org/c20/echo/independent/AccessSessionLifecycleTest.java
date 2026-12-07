package org.c20.echo.independent;

import static org.c20.echo.independent.AccessPrivacyTest.application;
import static org.c20.echo.independent.AccessPrivacyTest.cookie;
import static org.c20.echo.independent.AccessPrivacyTest.send;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

import java.net.http.HttpClient;
import java.time.Clock;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.Optional;
import java.util.UUID;
import java.util.concurrent.Executors;
import org.c20.echo.access.AccessService;
import org.c20.echo.access.AccountRepository;
import org.c20.echo.access.AuthenticatedSession;
import org.c20.echo.access.AuthenticatedSessionRepository;
import org.c20.echo.access.PendingAccessRepository;
import org.c20.echo.access.VerifiedIdentityService;
import org.c20.echo.integrations.IdentityProvider;
import org.c20.echo.security.AuthenticatedEncryptionService;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.TransactionStatus;
import org.testcontainers.postgresql.PostgreSQLContainer;
import org.testcontainers.utility.DockerImageName;
import tools.jackson.databind.json.JsonMapper;

class AccessSessionLifecycleTest {
  private final Clock clock = Clock.fixed(Instant.parse("2026-12-01T12:00:00Z"), ZoneOffset.UTC);
  private AuthenticatedSessionRepository sessions;
  private AccessService service;

  @BeforeEach
  void setUp() {
    sessions = mock(AuthenticatedSessionRepository.class);
    PlatformTransactionManager transactionManager = mock(PlatformTransactionManager.class);
    when(transactionManager.getTransaction(any())).thenReturn(mock(TransactionStatus.class));

    @SuppressWarnings("unchecked")
    ObjectProvider<AuthenticatedEncryptionService> encryption = mock(ObjectProvider.class);
    service =
        new AccessService(
            mock(AccountRepository.class),
            sessions,
            mock(PendingAccessRepository.class),
            mock(VerifiedIdentityService.class),
            encryption,
            clock,
            transactionManager);
  }

  @Test
  @DisplayName("IV_5_68cc54d991934d2a - RF_GA_5 logout revokes and rejects session")
  void logoutRevokesActiveSession() {
    UUID accountId = UUID.randomUUID();
    UUID sessionId = UUID.randomUUID();
    AuthenticatedSession session =
        new AuthenticatedSession(
            sessionId,
            accountId,
            "token-digest",
            "csrf-token",
            "CALLER",
            "ADULT",
            "ORDINARY",
            clock.instant().minusSeconds(60),
            clock.instant().plusSeconds(3600));
    when(sessions.findByIdAndRevokedAtIsNullAndExpiresAtAfter(sessionId, clock.instant()))
        .thenAnswer(
            invocation -> session.getRevokedAt() == null ? Optional.of(session) : Optional.empty());

    service.logout(sessionId, accountId);

    assertEquals(clock.instant(), session.getRevokedAt());
    assertThrows(AccessDeniedException.class, () -> service.session(sessionId));
  }

  @Test
  @DisplayName("IV_5_68cc54d991934d2a - RF_GA_5 expired session is rejected")
  void expiredSessionRejected() {
    UUID sessionId = UUID.randomUUID();
    when(sessions.findByIdAndRevokedAtIsNullAndExpiresAtAfter(sessionId, clock.instant()))
        .thenReturn(Optional.empty());

    assertThrows(AccessDeniedException.class, () -> service.session(sessionId));
  }

  @Test
  @DisplayName("IV_5_5d1e520e53b553e7 - RF_GA_5 REST logout revokes its protected credential")
  void restLogoutRevokesCredentialForProtectedOperation() throws Exception {
    var testClock = Clock.fixed(Instant.parse("2026-11-30T12:00:00Z"), ZoneOffset.UTC);
    var scheduler = Executors.newSingleThreadScheduledExecutor();
    var application = application(testClock, IdentityProvider.AgeCategory.ADULT, scheduler);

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

        var login =
            send(
                http,
                root,
                "POST",
                "/access/ordinary",
                "{\"declaredAgeCategory\":\"ADULT\",\"consentAccepted\":true,"
                    + "\"consentVersion\":\"echo-access-v1\",\"authenticationMethod\":\"SPID\"}",
                null,
                null);
        assertEquals(200, login.statusCode());
        var result = JSON.readValue(login.body(), AccessService.AccessOutcome.class);
        assertEquals("AUTHENTICATED", result.status());
        assertNotNull(result.session());
        String token = cookie(login, "__Host-echo-session");
        String csrf = login.headers().firstValue("X-Echo-CSRF").orElseThrow();

        assertEquals(
            200, send(http, root, "GET", "/notifications", null, token, null).statusCode());

        assertEquals(401, send(http, root, "GET", "/notifications", null, null, null).statusCode());
        var logout = send(http, root, "DELETE", "/access/session", null, token, csrf);
        assertEquals(204, logout.statusCode());
        assertEquals(
            401, send(http, root, "GET", "/notifications", null, token, null).statusCode());

        var revoked =
            context
                .getBean(AuthenticatedSessionRepository.class)
                .findById(result.session().sessionId())
                .orElseThrow();
        assertEquals(testClock.instant(), revoked.getRevokedAt());
      }
    } finally {
      scheduler.shutdownNow();
    }
  }

  private static final JsonMapper JSON = JsonMapper.builder().build();
}
