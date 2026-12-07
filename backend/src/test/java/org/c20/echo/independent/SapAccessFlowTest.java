package org.c20.echo.independent;

import static org.c20.echo.independent.AccessPrivacyTest.cookie;
import static org.c20.echo.independent.AccessPrivacyTest.send;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import jakarta.servlet.http.Cookie;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.sql.Timestamp;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.Optional;
import java.util.UUID;
import org.c20.echo.EchoApplication;
import org.c20.echo.access.AccessService;
import org.c20.echo.access.SapAccessController;
import org.c20.echo.access.SapAccessController.GuestAdmissionAcknowledgement;
import org.c20.echo.access.SapAccessService;
import org.c20.echo.access.SapAdmission;
import org.c20.echo.access.SapAdmissionRepository;
import org.c20.echo.access.SapDevicePolicy;
import org.c20.echo.access.SapGuestSession;
import org.c20.echo.access.SapGuestSessionRepository;
import org.c20.echo.access.SapInstallation;
import org.c20.echo.access.SapInstallationRepository;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.ArgumentCaptor;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.boot.SpringApplication;
import org.springframework.context.support.GenericApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.TransactionDefinition;
import org.springframework.transaction.TransactionStatus;
import org.springframework.transaction.support.SimpleTransactionStatus;
import org.testcontainers.postgresql.PostgreSQLContainer;
import org.testcontainers.utility.DockerImageName;
import tools.jackson.databind.json.JsonMapper;

@ExtendWith(MockitoExtension.class)
class SapAccessFlowTest {
  private static final Instant NOW = Instant.parse("2026-11-30T12:00:00Z");
  private static final String INSTALLATION_CREDENTIAL = "C".repeat(43);
  private static final UUID DEVICE_2 = UUID.fromString("00000000-0000-4000-8000-000000000002");
  private static final UUID DEVICE_23 = UUID.fromString("00000000-0000-4000-8000-000000000023");

  private static final JsonMapper JSON = JsonMapper.builder().build();
  private HttpClient http;
  private String root;

  @Mock private SapInstallationRepository installations;
  @Mock private SapAdmissionRepository admissions;
  @Mock private SapGuestSessionRepository sessions;

  private SapAccessService service;
  private SapAccessController controller;

  @BeforeEach
  void setUp() {
    service =
        new SapAccessService(
            installations,
            admissions,
            sessions,
            new SapDevicePolicy(3, Duration.ofHours(24)),
            Clock.fixed(NOW, ZoneOffset.UTC),
            new NoOpTransactionManager());
    controller = new SapAccessController(service, "");
  }

  @Test
  @DisplayName("TC_2.5: inhibited device is denied and the Caller receives the negative result")
  void inhibitedInstallationIsDenied() throws Exception {
    scenario(1, 403, "SAP_ACCESS_DENIED");
  }

  @Test
  @DisplayName("TC_2.6: exhausted usage limit blocks SAP and informs the Caller")
  void exhaustedQuotaIsDenied() throws Exception {
    SapInstallation installation = installation(DEVICE_2);
    when(installations.findByCredentialDigestForUpdate(anyString()))
        .thenReturn(Optional.of(installation));
    when(admissions.findByInstallationIdAndIdempotencyKeyDigest(any(UUID.class), anyString()))
        .thenReturn(Optional.empty());
    when(admissions.countByInstallationIdAndAdmittedAtAfter(
            DEVICE_2, NOW.minus(Duration.ofHours(24))))
        .thenReturn(3L);

    assertThrows(SapAccessService.QuotaExceededException.class, () -> admissionRequest(DEVICE_2));
    var denied = controller.quotaExceeded();
    assertEquals(429, denied.getStatusCode().value());
    assertEquals("SAP_QUOTA_EXCEEDED", denied.getBody().code());

    verify(admissions, never()).save(any(SapAdmission.class));
    verify(sessions, never()).save(any(SapGuestSession.class));
    scenario(3, 429, "SAP_QUOTA_EXCEEDED");
  }

  @Test
  @DisplayName("TC_2.7: eligible Caller is admitted as a guest and one use is recorded")
  void belowQuotaCreatesGuestSessionAndRecordsUse() throws Exception {
    SapInstallation installation = installation(DEVICE_23);
    when(installations.findByCredentialDigestForUpdate(anyString()))
        .thenReturn(Optional.of(installation));
    when(admissions.findByInstallationIdAndIdempotencyKeyDigest(any(UUID.class), anyString()))
        .thenReturn(Optional.empty());
    when(admissions.countByInstallationIdAndAdmittedAtAfter(
            DEVICE_23, NOW.minus(Duration.ofHours(24))))
        .thenReturn(2L);
    when(sessions.save(any(SapGuestSession.class)))
        .thenAnswer(invocation -> invocation.getArgument(0));
    when(admissions.save(any(SapAdmission.class)))
        .thenAnswer(invocation -> invocation.getArgument(0));

    var response = admissionRequest(DEVICE_23);
    assertEquals(201, response.getStatusCode().value());
    assertEquals("ADMITTED", response.getBody().status());
    assertEquals("CALLER", response.getBody().session().role());
    assertEquals(true, response.getBody().session().authenticated());
    assertEquals("SAP_GUEST", response.getBody().session().mode());
    assertEquals("MINOR", response.getBody().session().ageCategory());

    ArgumentCaptor<SapGuestSession> sessionCaptor = ArgumentCaptor.forClass(SapGuestSession.class);
    ArgumentCaptor<SapAdmission> admissionCaptor = ArgumentCaptor.forClass(SapAdmission.class);
    verify(sessions, times(1)).save(sessionCaptor.capture());
    verify(admissions, times(1)).save(admissionCaptor.capture());
    assertEquals(DEVICE_23, sessionCaptor.getValue().getInstallationId());
    assertEquals(DEVICE_23, admissionCaptor.getValue().getInstallationId());
    assertEquals(sessionCaptor.getValue().getId(), admissionCaptor.getValue().getSessionId());
    assertEquals(NOW, admissionCaptor.getValue().getAdmittedAt());
    scenario(2, 201, null);
  }

  private org.springframework.http.ResponseEntity<GuestAdmissionAcknowledgement> admissionRequest(
      UUID idempotencyKey) {
    var request = org.mockito.Mockito.mock(HttpServletRequest.class);
    var response = org.mockito.Mockito.mock(HttpServletResponse.class);
    when(request.getCookies())
        .thenReturn(new Cookie[] {new Cookie("echo-sap-installation", INSTALLATION_CREDENTIAL)});
    return controller.admitGuest(
        new SapAccessController.GuestAdmissionRequest(
            "AGE_14_TO_17", true, true, AccessService.NOTICE_VERSION),
        idempotencyKey,
        null,
        request,
        response);
  }

  private SapInstallation installation(UUID id) {
    return new SapInstallation(id, "synthetic-credential-digest", NOW.minus(Duration.ofDays(1)));
  }

  private static final class NoOpTransactionManager implements PlatformTransactionManager {
    @Override
    public TransactionStatus getTransaction(TransactionDefinition definition) {
      return new SimpleTransactionStatus();
    }

    @Override
    public void commit(TransactionStatus status) {}

    @Override
    public void rollback(TransactionStatus status) {}
  }

  private void scenario(int priorUses, int expectedStatus, String error) throws Exception {
    var app = new SpringApplication(EchoApplication.class);
    app.addInitializers(
        context ->
            ((GenericApplicationContext) context)
                .registerBean(
                    "independentTestClock",
                    Clock.class,
                    () -> Clock.fixed(NOW, ZoneOffset.UTC),
                    definition -> definition.setPrimary(true)));
    try (var db =
        new PostgreSQLContainer(
            DockerImageName.parse(
                "postgres@sha256:57a828ad76b719bbed499fc30f71754bbe37d78c8c4c990a1a2096380b8d7ca5"))) {
      db.start();
      try (var context =
              app.run(
                  "--server.port=0",
                  "--spring.datasource.url=" + db.getJdbcUrl(),
                  "--spring.datasource.username=" + db.getUsername(),
                  "--spring.datasource.password=" + db.getPassword(),
                  "--echo.encryption.key=" + "01".repeat(32),
                  "--echo.client.allowed-origins=https://echo.example.test",
                  "--echo.sap.maximum-admissions=3",
                  "--echo.sap.admission-window=PT24H",
                  "--echo.simulation.identity-role=HELPER");
          var client = HttpClient.newHttpClient()) {
        http = client;
        root =
            "http://127.0.0.1:" + context.getEnvironment().getRequiredProperty("local.server.port");
        var jdbc = context.getBean(JdbcTemplate.class);
        var first = httpAdmission(null);
        var prior = admitted(first);
        String installation = cookie(first, "echo-sap-installation");
        for (int i = 1; i < priorUses; i++) admitted(httpAdmission(installation));
        if (expectedStatus == 403) report(jdbc, prior.session().sessionId());
        var response = httpAdmission(installation);
        assertEquals(expectedStatus, response.statusCode());
        if (error == null) {
          var result = admitted(response);
          var session = result.session();
          assertEquals("ADMITTED", result.status());
          assertEquals("CALLER", session.role());
          assertEquals(true, session.authenticated());
          assertEquals("SAP_GUEST", session.mode());
          assertEquals("MINOR", session.ageCategory());
          var rows =
              jdbc.queryForList(
                  """
                  SELECT a.session_id FROM echo.sap_admissions a
                  JOIN echo.sap_guest_sessions s ON s.id=a.session_id AND s.installation_id=a.installation_id
                  WHERE a.id=? AND a.admitted_at=?
                  """,
                  result.admissionId(),
                  Timestamp.from(NOW));
          assertEquals(1, rows.size());
          assertEquals(session.sessionId(), rows.getFirst().get("session_id"));
          assertEquals(0L, count(jdbc, "accounts"));
        } else {
          assertEquals(error, JSON.readTree(response.body()).path("code").asText());
        }
        long uses = priorUses + (error == null ? 1 : 0);
        assertEquals(uses, count(jdbc, "sap_admissions"));
        assertEquals(uses, count(jdbc, "sap_guest_sessions"));
        assertEquals(1L, count(jdbc, "sap_installations"));
      }
    }
  }

  private static long count(JdbcTemplate jdbc, String table) {
    return jdbc.queryForObject("SELECT count(*) FROM echo." + table, Long.class);
  }

  private void report(JdbcTemplate jdbc, UUID sessionId) throws Exception {
    var login =
        send(
            http,
            root,
            "POST",
            "/access/ordinary",
            """
            {"declaredAgeCategory":"ADULT","consentAccepted":true,"consentVersion":"echo-access-v1","authenticationMethod":"SPID","entityCode":"ECHO-PARTNER"}
            """,
            null,
            null);
    assertEquals(200, login.statusCode());
    var helper = JSON.readValue(login.body(), AccessService.AccessOutcome.class).session();
    assertEquals("HELPER", helper.role());
    // Synthetic ended-session association; inhibition must result from the authorized report.
    jdbc.update(
        """
        INSERT INTO echo.sap_ended_sessions(session_id,installation_id,assigned_helper_id,ended_at)
        SELECT g.id,g.installation_id,h.account_id,? FROM echo.sap_guest_sessions g,echo.authenticated_sessions h
        WHERE g.id=? AND h.id=?
        """,
        Timestamp.from(NOW),
        sessionId,
        helper.sessionId());
    var result =
        send(
            http,
            root,
            "POST",
            "/sap/abuse-reports",
            "{\"sessionId\":\"" + sessionId + "\",\"category\":\"SUSPECTED_MISUSE\"}",
            cookie(login, "__Host-echo-session"),
            login.headers().firstValue("X-Echo-CSRF").orElseThrow());
    assertEquals(202, result.statusCode());
    assertEquals(1L, count(jdbc, "sap_abuse_reports"));
    assertEquals(
        1L,
        jdbc.queryForObject(
            "SELECT count(*) FROM echo.sap_installations WHERE inhibited_at IS NOT NULL",
            Long.class));
  }

  private static GuestAdmissionAcknowledgement admitted(HttpResponse<String> response)
      throws Exception {
    assertEquals(201, response.statusCode());
    return JSON.readValue(response.body(), GuestAdmissionAcknowledgement.class);
  }

  private HttpResponse<String> httpAdmission(String installation) throws Exception {
    var request =
        HttpRequest.newBuilder(URI.create(root + "/api/v1/sap/admissions"))
            .timeout(Duration.ofSeconds(10))
            .header("Origin", "https://echo.example.test")
            .header("Idempotency-Key", UUID.randomUUID().toString())
            .header("Content-Type", "application/json");
    if (installation != null) request.header("Cookie", installation);
    return http.send(
        request
            .POST(
                HttpRequest.BodyPublishers.ofString(
                    """
                {"declaredAgeCategory":"AGE_14_TO_17","parentInvolvementProblematic":true,"consentAccepted":true,"consentVersion":"echo-access-v1"}
                """))
            .build(),
        HttpResponse.BodyHandlers.ofString());
  }
}
