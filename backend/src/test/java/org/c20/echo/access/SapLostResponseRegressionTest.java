package org.c20.echo.access;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.util.UUID;
import org.c20.echo.EchoApplication;
import org.c20.echo.access.SapAccessController.GuestAdmissionAcknowledgement;
import org.junit.jupiter.api.Test;
import org.springframework.boot.SpringApplication;
import org.springframework.jdbc.core.JdbcTemplate;
import org.testcontainers.postgresql.PostgreSQLContainer;
import org.testcontainers.utility.DockerImageName;
import tools.jackson.databind.json.JsonMapper;

class SapLostResponseRegressionTest {
  private static final JsonMapper JSON = JsonMapper.builder().build();
  private static final String BODY =
      """
      {"declaredAgeCategory":"AGE_14_TO_17","parentInvolvementProblematic":true,"consentAccepted":true,"consentVersion":"echo-access-v1"}
      """;

  @Test
  void lostFirstAdmissionResponseDoesNotCreateAnotherSessionOrDebit() throws Exception {
    try (var db =
        new PostgreSQLContainer(
            DockerImageName.parse(
                "postgres@sha256:57a828ad76b719bbed499fc30f71754bbe37d78c8c4c990a1a2096380b8d7ca5"))) {
      db.start();
      try (var context =
              SpringApplication.run(
                  EchoApplication.class,
                  "--server.port=0",
                  "--spring.datasource.url=" + db.getJdbcUrl(),
                  "--spring.datasource.username=" + db.getUsername(),
                  "--spring.datasource.password=" + db.getPassword(),
                  "--echo.encryption.key=" + "01".repeat(32),
                  "--echo.client.allowed-origins=https://echo.example.test");
          var http = HttpClient.newHttpClient()) {
        String root =
            "http://127.0.0.1:" + context.getEnvironment().getRequiredProperty("local.server.port");
        var jdbc = context.getBean(JdbcTemplate.class);
        var prepared = send(http, root, false, null, null, true);
        assertEquals(204, prepared.statusCode());
        String setCookie =
            prepared.headers().allValues("Set-Cookie").stream()
                .filter(value -> value.startsWith("echo-sap-installation="))
                .findFirst()
                .orElseThrow();
        assertTrue(setCookie.contains("HttpOnly"));
        assertTrue(setCookie.contains("Secure"));
        String cookie = setCookie.split(";", 2)[0];
        assertCounts(jdbc, 1, 0);
        UUID key = UUID.randomUUID();
        var original = send(http, root, false, cookie, key, true);
        assertEquals(201, original.statusCode());
        // The client discards the admission response, retaining only the pre-established
        // installation and key.
        assertCounts(jdbc, 1, 1);
        var reopened = send(http, root, false, cookie, null, true);
        assertEquals(204, reopened.statusCode());
        assertTrue(reopened.headers().allValues("Set-Cookie").isEmpty());
        assertSameAdmission(original, send(http, root, false, cookie, key, true));
        assertCounts(jdbc, 1, 1);
        assertEquals(403, send(http, root, false, null, key, true).statusCode());
        assertEquals(409, send(http, root, false, null, key, false).statusCode());
        assertCounts(jdbc, 1, 1);

        // Native clients retain the pre-admission opaque credential; no session header is issued by
        // preparation.
        var nativePrepared = send(http, root, true, null, null, true);
        assertEquals(204, nativePrepared.statusCode());
        assertFalse(nativePrepared.headers().firstValue("X-Echo-Native-Session").isPresent());
        String nativeCredential =
            nativePrepared.headers().firstValue("X-Echo-Native-Installation").orElseThrow();
        assertCounts(jdbc, 2, 1);
        UUID nativeKey = UUID.randomUUID();
        var nativeFirst = send(http, root, true, nativeCredential, nativeKey, true);
        assertSameAdmission(nativeFirst, send(http, root, true, nativeCredential, nativeKey, true));
        assertEquals(409, send(http, root, true, nativeCredential, key, true).statusCode());
        assertCounts(jdbc, 2, 2);

        // Concurrent unbound legacy retries cannot create a second installation/session for the
        // same key.
        UUID legacyKey = UUID.randomUUID();
        var first =
            http.sendAsync(
                request(root, false, null, legacyKey, false), HttpResponse.BodyHandlers.ofString());
        var second =
            http.sendAsync(
                request(root, false, null, legacyKey, false), HttpResponse.BodyHandlers.ofString());
        assertEquals(
            java.util.List.of(201, 409),
            java.util.stream.Stream.of(first.get().statusCode(), second.get().statusCode())
                .sorted()
                .toList());
        assertCounts(jdbc, 3, 3);
      }
    }
  }

  private static void assertSameAdmission(HttpResponse<String> original, HttpResponse<String> retry)
      throws Exception {
    assertEquals(201, original.statusCode());
    assertEquals(201, retry.statusCode());
    var first = JSON.readValue(original.body(), GuestAdmissionAcknowledgement.class);
    var second = JSON.readValue(retry.body(), GuestAdmissionAcknowledgement.class);
    assertEquals(first.admissionId(), second.admissionId());
    assertEquals(first.session().sessionId(), second.session().sessionId());
  }

  private static void assertCounts(JdbcTemplate jdbc, long installations, long admissions) {
    assertEquals(
        installations,
        jdbc.queryForObject("select count(*) from echo.sap_installations", Long.class));
    assertEquals(
        admissions, jdbc.queryForObject("select count(*) from echo.sap_admissions", Long.class));
    assertEquals(
        admissions,
        jdbc.queryForObject("select count(*) from echo.sap_guest_sessions", Long.class));
    assertEquals(0L, jdbc.queryForObject("select count(*) from echo.accounts", Long.class));
  }

  private static HttpResponse<String> send(
      HttpClient http,
      String root,
      boolean nativeClient,
      String credential,
      UUID key,
      boolean bound)
      throws Exception {
    return http.send(
        request(root, nativeClient, credential, key, bound), HttpResponse.BodyHandlers.ofString());
  }

  private static HttpRequest request(
      String root, boolean nativeClient, String credential, UUID key, boolean bound) {
    var request =
        HttpRequest.newBuilder(
                URI.create(root + "/api/v1/sap/" + (key == null ? "installations" : "admissions")))
            .timeout(Duration.ofSeconds(30));
    if (nativeClient) {
      request.header("X-Echo-Native", "true");
      if (credential != null) request.header("X-Echo-SAP-Installation", credential);
    } else {
      request.header("Origin", "https://echo.example.test");
      if (credential != null) request.header("Cookie", credential);
    }
    if (key == null) return request.POST(HttpRequest.BodyPublishers.noBody()).build();
    request.header("Idempotency-Key", key.toString()).header("Content-Type", "application/json");
    if (bound) request.header("X-Echo-SAP-Bound", "true");
    return request.POST(HttpRequest.BodyPublishers.ofString(BODY)).build();
  }
}
