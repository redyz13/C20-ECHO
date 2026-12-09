package org.c20.echo.escalation;

import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Timestamp;
import java.time.Instant;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.c20.echo.security.AuthenticatedEncryptionService.EncryptedValue;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

@Repository
class EscalationRepository {
  private final JdbcTemplate jdbc;

  EscalationRepository(JdbcTemplate jdbc) {
    this.jdbc = jdbc;
  }

  void create(UUID id, UUID session, UUID helper, Instant now) {
    jdbc.update(
        """
        INSERT INTO echo.escalations (id, session_id, helper_id, status, updated_at)
        VALUES (?, ?, ?, 'FALLBACK', ?)
        """,
        id,
        session,
        helper,
        stamp(now));
  }

  Optional<Procedure> lock(UUID id) {
    return jdbc
        .query("SELECT * FROM echo.escalations WHERE id = ? FOR UPDATE", this::procedure, id)
        .stream()
        .findFirst();
  }

  Optional<Procedure> forSession(UUID id) {
    return jdbc
        .query(
            """
        SELECT * FROM echo.escalations WHERE session_id = ? AND ended_at IS NULL
        """,
            this::procedure,
            id)
        .stream()
        .findFirst();
  }

  List<Procedure> assignments(UUID supervisor) {
    return jdbc.query(
        """
        SELECT * FROM echo.escalations WHERE supervisor_id = ? ORDER BY updated_at DESC, id
        """,
        this::procedure,
        supervisor);
  }

  Optional<UUID> availableSupervisor(Procedure procedure, Instant now) {
    return jdbc
        .queryForList(
            """
        SELECT supervisor.id FROM echo.accounts supervisor
        JOIN echo.accounts helper ON helper.id = ? AND helper.entity_code = supervisor.entity_code
        WHERE supervisor.role = 'SUPERVISOR'
          AND EXISTS (SELECT 1 FROM echo.authenticated_sessions s WHERE s.account_id = supervisor.id
            AND s.revoked_at IS NULL AND s.expires_at > ?)
          AND NOT EXISTS (SELECT 1 FROM echo.escalation_assignments a
            WHERE a.escalation_id = ? AND a.supervisor_id = supervisor.id)
          AND NOT EXISTS (SELECT 1 FROM echo.escalations e
            WHERE e.supervisor_id = supervisor.id AND e.ended_at IS NULL)
        ORDER BY supervisor.created_at, supervisor.id
        LIMIT 1 FOR NO KEY UPDATE OF supervisor SKIP LOCKED
        """,
            UUID.class,
            procedure.helperId(),
            stamp(now),
            procedure.id())
        .stream()
        .findFirst();
  }

  void assign(UUID id, UUID supervisor, Instant now, Instant deadline) {
    jdbc.update("INSERT INTO echo.escalation_assignments VALUES (?, ?)", id, supervisor);
    jdbc.update(
        """
        UPDATE echo.escalations SET supervisor_id = ?, status = 'PENDING_CONFIRMATION',
          updated_at = ?, confirmation_due = ? WHERE id = ?
        """,
        supervisor,
        stamp(now),
        stamp(deadline),
        id);
  }

  void fallback(UUID id, Instant now) {
    jdbc.update(
        """
        UPDATE echo.escalations SET supervisor_id = NULL, status = 'FALLBACK',
          updated_at = ?, confirmation_due = NULL WHERE id = ?
        """,
        stamp(now),
        id);
  }

  void confirm(UUID id, Instant now) {
    jdbc.update(
        """
        UPDATE echo.escalations SET status = 'ACTIVE', confirmation_due = NULL, updated_at = ?
        WHERE id = ?
        """,
        stamp(now),
        id);
  }

  void beginHandover(UUID id, UUID operation, Instant now, Instant due) {
    jdbc.update(
        """
        UPDATE echo.escalations SET handover_id = ?, handover_status = 'PENDING',
          status = 'HANDOVER_PENDING', updated_at = ?, handover_updated_at = ?, handover_due = ?
        WHERE id = ?
        """,
        operation,
        stamp(now),
        stamp(now),
        stamp(due),
        id);
  }

  void finishHandover(Procedure procedure, String outcome, Instant now) {
    String status =
        switch (outcome) {
          case "CONFIRMED" -> "HANDOVER_CONFIRMED";
          case "PENDING" -> "HANDOVER_PENDING";
          default -> procedure.supervisorId() == null ? "FALLBACK" : "ACTIVE";
        };
    jdbc.update(
        """
        UPDATE echo.escalations SET handover_status = ?, status = ?,
          updated_at = ?, handover_updated_at = ?, handover_due = NULL
        WHERE id = ?
        """,
        outcome,
        status,
        stamp(now),
        stamp(now),
        procedure.id());
  }

  void conclude(UUID id, String outcome, Instant now) {
    jdbc.update(
        """
        UPDATE echo.escalations SET status = 'RESOLVED', updated_at = ?,
          ended_at = ?, outcome = ? WHERE id = ?
        """,
        stamp(now),
        stamp(now),
        outcome,
        id);
  }

  List<UUID> dueWork(Instant now, Instant auditCutoff) {
    return jdbc.queryForList(
        """
        SELECT id FROM echo.escalations WHERE
          confirmation_due <= ? OR handover_due <= ?
          OR (audit_logged_at IS NULL AND ended_at <= ?)
        ORDER BY updated_at, id
        """,
        UUID.class,
        stamp(now),
        stamp(now),
        stamp(auditCutoff));
  }

  void audit(Procedure procedure, Instant now) {
    jdbc.update(
        """
        INSERT INTO echo.audit_events
          (id, actor_reference, secondary_actor_reference, operation, resource_type,
           resource_id, recorded_at, completed_at, outcome)
        VALUES (?, encode(sha256(convert_to(?, 'UTF8')), 'hex'),
          encode(sha256(convert_to(?, 'UTF8')), 'hex'), 'ESCALATION_COMPLETED',
          'ESCALATION', ?, ?, ?, ?)
        ON CONFLICT (id) DO NOTHING
        """,
        procedure.id(),
        procedure.helperId().toString(),
        procedure.supervisorId() == null ? null : procedure.supervisorId().toString(),
        procedure.id(),
        stamp(now),
        stamp(procedure.endedAt()),
        procedure.outcome());
    jdbc.update(
        "UPDATE echo.escalations SET audit_logged_at = ? WHERE id = ?", stamp(now), procedure.id());
  }

  void report(UUID id, UUID escalation, String entity, EncryptedValue content, Instant now) {
    jdbc.update(
        """
        INSERT INTO echo.fallback_reports
          (id, escalation_id, entity_code, recorded_at, format_version, key_version, nonce, ciphertext)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        id,
        escalation,
        entity,
        stamp(now),
        content.formatVersion(),
        content.keyVersion(),
        content.nonce(),
        content.ciphertext());
  }

  List<ReportListItem> reports(String entity) {
    return jdbc.query(
        """
        SELECT id, recorded_at, reviewed FROM echo.fallback_reports
        WHERE entity_code = ? ORDER BY recorded_at DESC, id
        """,
        (row, index) ->
            new ReportListItem(
                row.getObject("id", UUID.class),
                time(row, "recorded_at"),
                row.getBoolean("reviewed")),
        entity);
  }

  Optional<Report> report(UUID id, String entity) {
    return jdbc
        .query(
            "SELECT * FROM echo.fallback_reports WHERE id = ? AND entity_code = ?",
            (row, index) ->
                new Report(
                    row.getObject("id", UUID.class),
                    row.getObject("escalation_id", UUID.class),
                    time(row, "recorded_at"),
                    row.getBoolean("reviewed"),
                    new EncryptedValue(
                        row.getString("format_version"), row.getString("key_version"),
                        row.getString("nonce"), row.getString("ciphertext"))),
            id,
            entity)
        .stream()
        .findFirst();
  }

  void review(UUID id, String entity) {
    jdbc.update(
        "UPDATE echo.fallback_reports SET reviewed = TRUE WHERE id = ? AND entity_code = ?",
        id,
        entity);
  }

  private Procedure procedure(ResultSet row, int index) throws SQLException {
    return new Procedure(
        row.getObject("id", UUID.class),
        row.getObject("session_id", UUID.class),
        row.getObject("helper_id", UUID.class),
        row.getObject("supervisor_id", UUID.class),
        row.getString("status"),
        time(row, "updated_at"),
        time(row, "confirmation_due"),
        row.getObject("handover_id", UUID.class),
        row.getString("handover_status"),
        time(row, "handover_due"),
        time(row, "handover_updated_at"),
        row.getString("outcome"),
        time(row, "ended_at"),
        time(row, "audit_logged_at"));
  }

  private static Timestamp stamp(Instant at) {
    return Timestamp.from(at);
  }

  private static Instant time(ResultSet row, String name) throws SQLException {
    Timestamp value = row.getTimestamp(name);
    return value == null ? null : value.toInstant();
  }

  record Procedure(
      UUID id,
      UUID sessionId,
      UUID helperId,
      UUID supervisorId,
      String status,
      Instant updatedAt,
      Instant confirmationDue,
      UUID handoverId,
      String handoverStatus,
      Instant handoverDue,
      Instant handoverUpdatedAt,
      String outcome,
      Instant endedAt,
      Instant auditLoggedAt) {}

  record ReportListItem(UUID reportId, Instant recordedAt, boolean reviewed) {}

  record Report(
      UUID id, UUID escalationId, Instant recordedAt, boolean reviewed, EncryptedValue content) {}
}
