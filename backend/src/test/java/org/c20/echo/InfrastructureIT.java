package org.c20.echo;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.net.http.WebSocket;
import java.net.http.WebSocketHandshakeException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.DriverManager;
import java.time.Duration;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.TimeUnit;
import org.flywaydb.core.Flyway;
import org.junit.jupiter.api.Test;
import org.springframework.boot.SpringApplication;
import org.testcontainers.postgresql.PostgreSQLContainer;
import org.testcontainers.utility.DockerImageName;

class InfrastructureIT {
  private static final DockerImageName POSTGRES =
      DockerImageName.parse(
          "postgres@sha256:57a828ad76b719bbed499fc30f71754bbe37d78c8c4c990a1a2096380b8d7ca5");
  private static final String WEB_ORIGIN = "https://echo.example.test";

  @Test
  void validatesFreshPostgresEndpointsAndUpgradesIntegratedSchemaWhenApplicable() throws Exception {
    try (PostgreSQLContainer database = new PostgreSQLContainer(POSTGRES)) {
      database.start();
      try (var context =
              SpringApplication.run(
                  EchoApplication.class,
                  "--server.port=0",
                  "--spring.datasource.url=" + database.getJdbcUrl(),
                  "--spring.datasource.username=" + database.getUsername(),
                  "--spring.datasource.password=" + database.getPassword(),
                  "--echo.client.allowed-origins=" + WEB_ORIGIN);
          var client = HttpClient.newHttpClient()) {
        Integer port = context.getEnvironment().getProperty("local.server.port", Integer.class);
        assertNotNull(port);
        String base = "http://127.0.0.1:" + port;
        HttpResponse<String> healthy = get(client, base + "/actuator/health", WEB_ORIGIN);
        assertEquals(200, healthy.statusCode());
        assertTrue(healthy.body().contains("\"status\":\"UP\""));
        assertFalse(healthy.body().contains("components"));
        assertTrue(healthy.headers().firstValue("Set-Cookie").isEmpty());
        assertEquals(
            WEB_ORIGIN, healthy.headers().firstValue("Access-Control-Allow-Origin").orElseThrow());
        assertEquals(
            403,
            get(client, base + "/actuator/health", "https://foreign.example.test").statusCode());
        HttpResponse<String> denied = get(client, base + "/actuator/env", WEB_ORIGIN);
        assertEquals(403, denied.statusCode());
        assertTrue(denied.headers().firstValue("Set-Cookie").isEmpty());
        assertSignalingDenied(client, port);
        flyway(database, "classpath:db/migration").validate();

        try (var connection =
                DriverManager.getConnection(
                    database.getJdbcUrl(), database.getUsername(), database.getPassword());
            var statement = connection.createStatement();
            var results =
                statement.executeQuery(
                    "SELECT success FROM echo.flyway_schema_history WHERE version = '1'")) {
          assertTrue(results.next());
          assertTrue(results.getBoolean(1));
        }
      }
    }
    verifyUpgradeIfApplicable();
  }

  private static void verifyUpgradeIfApplicable() throws Exception {
    String previous = System.getenv("ECHO_PREVIOUS_MIGRATIONS");
    if (previous == null || previous.isBlank()) {
      System.out.println("Flyway upgrade not evaluated: no previous baseline supplied.");
      return;
    }
    Path directory = Path.of(previous).toAbsolutePath();
    try (var paths = Files.list(directory)) {
      if (paths.noneMatch(path -> path.getFileName().toString().endsWith(".sql"))) {
        System.out.println(
            "Flyway upgrade not applicable: initial integration has no prior migrations.");
        return;
      }
    }
    try (PostgreSQLContainer database = new PostgreSQLContainer(POSTGRES)) {
      database.start();
      Flyway baseline = flyway(database, "filesystem:" + directory);
      assertTrue(baseline.migrate().migrationsExecuted > 0);
      baseline.validate();
      Flyway candidate = flyway(database, "classpath:db/migration");
      candidate.migrate();
      candidate.validate();
      assertEquals(0, candidate.info().pending().length);
      System.out.println("Flyway upgrade from the previous integrated baseline validated.");
    }
  }

  private static Flyway flyway(PostgreSQLContainer database, String location) {
    return Flyway.configure()
        .dataSource(database.getJdbcUrl(), database.getUsername(), database.getPassword())
        .schemas("echo")
        .locations(location)
        .cleanDisabled(true)
        .validateOnMigrate(true)
        .load();
  }

  private static HttpResponse<String> get(HttpClient client, String url, String origin)
      throws Exception {
    return client.send(
        HttpRequest.newBuilder(URI.create(url))
            .timeout(Duration.ofSeconds(10))
            .header("Origin", origin)
            .GET()
            .build(),
        HttpResponse.BodyHandlers.ofString());
  }

  private static void assertSignalingDenied(HttpClient client, int port) {
    ExecutionException rejection =
        assertThrows(
            ExecutionException.class,
            () ->
                client
                    .newWebSocketBuilder()
                    .connectTimeout(Duration.ofSeconds(5))
                    .header("Origin", WEB_ORIGIN)
                    .buildAsync(
                        URI.create("ws://127.0.0.1:" + port + "/ws/signaling"),
                        new WebSocket.Listener() {})
                    .get(10, TimeUnit.SECONDS));
    assertTrue(rejection.getCause() instanceof WebSocketHandshakeException);
    WebSocketHandshakeException failure = (WebSocketHandshakeException) rejection.getCause();
    assertEquals(403, failure.getResponse().statusCode());
  }
}
