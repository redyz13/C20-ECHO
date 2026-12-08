package org.c20.echo.independent;

import static org.c20.echo.independent.AccessPrivacyTest.cookie;
import static org.c20.echo.independent.AccessPrivacyTest.send;
import static org.c20.echo.integrations.IdentityProvider.Role.*;
import static org.c20.echo.integrations.MockExternalServicesFactory.Outcome.*;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.*;
import static org.mockito.Mockito.*;

import java.net.http.HttpClient;
import java.net.http.HttpResponse;
import java.time.*;
import java.util.UUID;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import org.c20.echo.EchoApplication;
import org.c20.echo.integrations.*;
import org.c20.echo.integrations.IdentityProvider.Role;
import org.c20.echo.integrations.MockExternalServicesFactory.Outcome;
import org.junit.jupiter.api.*;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.springframework.boot.SpringApplication;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.context.support.GenericApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import org.testcontainers.postgresql.PostgreSQLContainer;
import org.testcontainers.utility.DockerImageName;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

class VerifiedSupervisorAccessTest extends ProfileTestFixture {
  @ParameterizedTest(name = "{0}: ordinary Supervisor authorization")
  @CsvSource({
    "TC_3.7,NONE,SUCCESS,200,REFUSED",
    "TC_3.8,ECHO-PARTNER,TIMEOUT,503,PROVIDER_UNAVAILABLE",
    "TC_3.9,ECHO-PARTNER,NEGATIVE,200,REFUSED",
    "TC_3.10,ECHO-PARTNER,SUCCESS,200,AUTHENTICATED"
  })
  void supervisorAdmission(String id, String code, Outcome result, int status, String expected)
      throws Exception {
    role = SUPERVISOR;
    partnerOutcome = result;
    var response = admission(code.equals("NONE") ? null : code);
    result(response, status, expected);
    verify(partner, times(code.equals("NONE") ? 0 : 1))
        .verify(any(), anyString(), eq("ROLE_ADMISSION"));
    boolean granted = expected.equals("AUTHENTICATED");
    assertEquals(granted ? 1 : 0, count("authenticated_sessions"));
    if (granted) {
      assertEquals("SUPERVISOR", json(response).get("session").get("role").asText());
      expect(request(actor(response), "GET", "/helpers", null), 200, "items");
    } else {
      assertTrue(response.headers().firstValue("X-Echo-CSRF").isEmpty());
    }
  }
}

abstract class ProfileTestFixture {
  static final Instant NOW = Instant.parse("2026-11-30T12:00:00Z");
  static final JsonMapper JSON = JsonMapper.builder().build();
  static final String PROFILE = "/profiles/me", AVAIL = "/helpers/me/availability";
  static final String SLOT =
      """
      {"slots":[{"dayOfWeek":"MONDAY","startTime":"11:00","endTime":"13:00","timeZone":"UTC"}]}
      """;
  static PostgreSQLContainer db;
  static ConfigurableApplicationContext context;
  static JdbcTemplate jdbc;
  static HttpClient http;
  static String root;
  static ScheduledExecutorService scheduler;
  static PartnerQualificationProvider partner;
  static volatile Role role;
  static volatile Outcome partnerOutcome;

  static MockExternalServicesFactory provider() {
    var settings =
        new MockExternalServicesFactory.SimulationSettings(
            SUCCESS,
            SUCCESS,
            partnerOutcome,
            partnerOutcome,
            SUCCESS,
            SUCCESS,
            role,
            IdentityProvider.AgeCategory.ADULT,
            Duration.ZERO,
            Duration.ofMillis(500));
    return new MockExternalServicesFactory(settings, scheduler);
  }

  @BeforeAll
  static void start() {
    db =
        new PostgreSQLContainer(
            DockerImageName.parse(
                "postgres@sha256:57a828ad76b719bbed499fc30f71754bbe37d78c8c4c990a1a2096380b8d7ca5"));
    db.start();
    scheduler = Executors.newSingleThreadScheduledExecutor();
    var identity = mock(IdentityProvider.class);
    partner = mock(PartnerQualificationProvider.class);
    when(identity.authenticate()).thenAnswer(i -> provider().identityProvider().authenticate());
    when(partner.verify(any(), anyString(), anyString()))
        .thenAnswer(
            i ->
                provider()
                    .partnerQualificationProvider()
                    .verify(i.getArgument(0), i.getArgument(1), i.getArgument(2)));
    role = CALLER;
    partnerOutcome = SUCCESS;
    var factory = spy(provider());
    doReturn(identity).when(factory).identityProvider();
    doReturn(partner).when(factory).partnerQualificationProvider();
    var app = new SpringApplication(EchoApplication.class);
    app.addInitializers(
        c -> {
          var registry = (GenericApplicationContext) c;
          registry.registerBean(
              "profileTestClock",
              Clock.class,
              () -> Clock.fixed(NOW, ZoneOffset.UTC),
              d -> d.setPrimary(true));
          registry.registerBean(
              "profileTestProviders",
              ExternalServicesFactory.class,
              () -> factory,
              d -> d.setPrimary(true));
        });
    context =
        app.run(
            "--server.port=0",
            "--spring.datasource.url=" + db.getJdbcUrl(),
            "--spring.datasource.username=" + db.getUsername(),
            "--spring.datasource.password=" + db.getPassword(),
            "--echo.encryption.key=" + "01".repeat(32),
            "--echo.client.allowed-origins=https://echo.example.test",
            "--echo.retention.categories.audit-events=PT24H");
    jdbc = context.getBean(JdbcTemplate.class);
    http = HttpClient.newHttpClient();
    root = "http://127.0.0.1:" + context.getEnvironment().getRequiredProperty("local.server.port");
  }

  @AfterAll
  static void stop() {
    if (http != null) http.close();
    if (context != null) context.close();
    if (scheduler != null) scheduler.shutdownNow();
    if (db != null) db.close();
  }

  @BeforeEach
  void resetData() {
    jdbc.execute(
        "TRUNCATE echo.accounts, echo.notifications, echo.audit_events, echo.pending_access CASCADE");
    partnerOutcome = SUCCESS;
    clearInvocations(partner);
  }

  static HttpResponse<String> admission(String code) throws Exception {
    String body =
        """
        {"declaredAgeCategory":"ADULT","consentAccepted":true,"consentVersion":"echo-access-v1",
        "authenticationMethod":"SPID","entityCode":%s}
        """
            .formatted(code == null ? "null" : "\"" + code + "\"");
    return send(http, root, "POST", "/access/ordinary", body, null, null);
  }

  static Actor login(Role selected) throws Exception {
    role = selected;
    // Caller admission remains independent of Partner affiliation; Helper/Supervisor require it.
    var response = admission(selected == CALLER ? null : "ECHO-PARTNER");
    result(response, 200, "AUTHENTICATED");
    assertEquals(selected.name(), json(response).get("session").get("role").asText());
    return actor(response);
  }

  static Actor actor(HttpResponse<String> response) throws Exception {
    UUID session = UUID.fromString(json(response).get("session").get("sessionId").asText());
    UUID account =
        jdbc.queryForObject(
            "SELECT account_id FROM echo.authenticated_sessions WHERE id=?", UUID.class, session);
    return new Actor(
        account,
        cookie(response, "__Host-echo-session"),
        response.headers().firstValue("X-Echo-CSRF").orElseThrow());
  }

  record Actor(UUID id, String token, String csrf) {
    String quals() {
      return "/helpers/" + id + "/qualifications";
    }
  }

  static HttpResponse<String> request(Actor a, String method, String path, String body)
      throws Exception {
    return send(http, root, method, path, body, a.token(), a.csrf());
  }

  static JsonNode json(HttpResponse<String> response) throws Exception {
    return JSON.readTree(response.body());
  }

  static void expect(HttpResponse<String> response, int status, String text) {
    assertEquals(status, response.statusCode(), response.body());
    assertTrue(response.body().contains(text), response.body());
  }

  static int count(String table) {
    return jdbc.queryForObject("SELECT count(*) FROM echo." + table, Integer.class);
  }

  static void result(HttpResponse<String> response, int status, String value) throws Exception {
    assertEquals(status, response.statusCode(), response.body());
    assertEquals(value, json(response).get(status == 200 ? "status" : "code").asText());
  }

  static void assign(Actor s, Actor h, String... items) throws Exception {
    String body = "{\"items\":[" + String.join(",", items) + "]}";
    expect(request(s, "PUT", h.quals(), body), 200, "items");
  }

  static HttpResponse<String> verifyA(Actor s, Actor h) throws Exception {
    return request(s, "POST", h.quals() + "/verification", "{\"qualificationCode\":\"A\"}");
  }

  static String assignment(String code, boolean active) {
    return "{\"code\":\"" + code + "\",\"active\":" + active + ",\"acceptsMinorCallers\":true}";
  }
}
