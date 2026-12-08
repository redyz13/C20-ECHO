package org.c20.echo.requests;

import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.SQLException;
import java.sql.Statement;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.UUID;
import org.flywaydb.core.Flyway;
import org.junit.jupiter.api.Test;
import org.testcontainers.postgresql.PostgreSQLContainer;
import org.testcontainers.utility.DockerImageName;

class RequestLifecyclePersistenceTest {
  private static final DockerImageName POSTGRES =
      DockerImageName.parse(
          "postgres@sha256:57a828ad76b719bbed499fc30f71754bbe37d78c8c4c990a1a2096380b8d7ca5");
  private static final Instant CREATED = Instant.parse("2026-11-30T10:00:00Z");

  @Test
  void v6PersistsRequestCategoriesAndEnforcesOneActiveRequestPerCaller() throws Exception {
    try (PostgreSQLContainer database = new PostgreSQLContainer(POSTGRES)) {
      database.start();
      Flyway.configure()
          .dataSource(database.getJdbcUrl(), database.getUsername(), database.getPassword())
          .schemas("echo")
          .locations("classpath:db/migration")
          .cleanDisabled(true)
          .load()
          .migrate();

      UUID callerId = UUID.randomUUID();
      try (Connection connection =
          DriverManager.getConnection(
              database.getJdbcUrl(), database.getUsername(), database.getPassword())) {
        insertAccount(connection, callerId, "CALLER");
        UUID firstRequest = UUID.randomUUID();
        insertRequest(connection, firstRequest, callerId, "WAITING");
        insertCategory(connection, firstRequest);

        assertThrows(
            SQLException.class,
            () -> insertRequest(connection, UUID.randomUUID(), callerId, "WAITING"));

        UUID cancelledRequest = UUID.randomUUID();
        insertRequest(connection, cancelledRequest, callerId, "CANCELLED");
        insertCategory(connection, cancelledRequest);
        try (var statement = connection.createStatement()) {
          statement.executeUpdate(
              "UPDATE echo.listening_requests SET status = 'CANCELLED' WHERE id = '"
                  + firstRequest
                  + "'");
        }
        UUID nextRequest = UUID.randomUUID();
        insertRequest(connection, nextRequest, callerId, "WAITING");
        insertCategory(connection, nextRequest);

        try (Statement statement = connection.createStatement();
            var result =
                statement.executeQuery(
                    "SELECT category_id FROM echo.listening_request_categories "
                        + "WHERE request_id = '"
                        + firstRequest
                        + "'")) {
          assertTrue(result.next());
          assertTrue("ANXIETY".equals(result.getString(1)));
        }
      }
    }
  }

  private static void insertAccount(Connection connection, UUID id, String role)
      throws SQLException {
    try (var statement =
        connection.prepareStatement(
            """
            INSERT INTO echo.accounts
              (id, identity_digest, role, age_category, identity_format,
               identity_key_version, identity_nonce, identity_ciphertext, consent_format,
               consent_key_version, consent_nonce, consent_ciphertext, created_at)
            VALUES (?, ?, ?, 'ADULT', 'TEST', 'TEST', 'TEST', '', 'TEST', 'TEST', 'TEST', '', ?)
            """)) {
      statement.setObject(1, id);
      statement.setString(2, UUID.randomUUID().toString().replace("-", ""));
      statement.setString(3, role);
      statement.setObject(4, CREATED.atOffset(ZoneOffset.UTC));
      statement.executeUpdate();
    }
  }

  private static void insertRequest(
      Connection connection, UUID requestId, UUID callerId, String status) throws SQLException {
    try (var statement =
        connection.prepareStatement(
            """
            INSERT INTO echo.listening_requests
              (id, caller_reference, caller_account_id, caller_session_id, caller_mode,
               caller_is_minor, description, desired_channel, status, assigned_helper_id,
               session_id, created_at, updated_at, overall_deadline, proposal_deadline,
               caller_last_seen_at, decision_at)
            VALUES (?, ?, ?, NULL, 'ORDINARY', FALSE, NULL, 'CHAT', ?, NULL, NULL, ?, ?, ?, NULL, ?, NULL)
            """)) {
      statement.setObject(1, requestId);
      statement.setString(2, callerId.toString());
      statement.setObject(3, callerId);
      statement.setString(4, status);
      statement.setObject(5, CREATED.atOffset(ZoneOffset.UTC));
      statement.setObject(6, CREATED.atOffset(ZoneOffset.UTC));
      statement.setObject(7, CREATED.plusSeconds(600).atOffset(ZoneOffset.UTC));
      statement.setObject(8, CREATED.atOffset(ZoneOffset.UTC));
      statement.executeUpdate();
    }
  }

  private static void insertCategory(Connection connection, UUID requestId) throws SQLException {
    try (var statement =
        connection.prepareStatement(
            """
            INSERT INTO echo.listening_request_categories (request_id, category_id)
            VALUES (?, 'ANXIETY')
            """)) {
      statement.setObject(1, requestId);
      statement.executeUpdate();
    }
  }
}
