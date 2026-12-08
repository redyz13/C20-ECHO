package org.c20.echo.feedback;

import java.sql.Timestamp;
import java.time.Instant;
import java.util.List;
import java.util.OptionalDouble;
import java.util.UUID;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

@Repository
class SessionFeedbackRepository {
  private final JdbcTemplate jdbc;

  SessionFeedbackRepository(JdbcTemplate jdbc) {
    this.jdbc = jdbc;
  }

  void lockHelper(UUID helper) {
    jdbc.queryForList(
        "SELECT id FROM echo.accounts WHERE id = ? FOR NO KEY UPDATE", UUID.class, helper);
  }

  void insert(UUID session, UUID caller, UUID helper, int rating, String issue, Instant now) {
    jdbc.update(
        """
        INSERT INTO echo.session_feedback (session_id, caller_account_id, helper_id, rating, issue, recorded_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        session,
        caller,
        helper,
        rating,
        issue,
        Timestamp.from(now));
  }

  OptionalDouble affinity(UUID caller, UUID helper) {
    Double mean =
        jdbc.queryForObject(
            """
        SELECT AVG(rating) FROM echo.session_feedback WHERE caller_account_id = ? AND helper_id = ?
        """,
            Double.class,
            caller,
            helper);
    return mean == null ? OptionalDouble.empty() : OptionalDouble.of(mean);
  }

  int interruptionCount(UUID helper) {
    return jdbc.queryForObject(
        """
        SELECT COUNT(*) FROM echo.session_feedback WHERE helper_id = ? AND issue = 'NON_AGREED_DISCONNECTION'
        """,
        Integer.class,
        helper);
  }

  List<UUID> supervisors(UUID helper) {
    return jdbc.queryForList(
        """
        SELECT supervisor.id FROM echo.accounts supervisor
        JOIN echo.accounts helper ON helper.id = ? AND helper.entity_code = supervisor.entity_code
        WHERE supervisor.role = 'SUPERVISOR'
        ORDER BY supervisor.id
        """,
        UUID.class,
        helper);
  }

  void createAlert(UUID alert, UUID supervisor, UUID helper, int count, Instant now) {
    jdbc.update(
        """
        INSERT INTO echo.interruption_alerts (id, supervisor_id, helper_id, report_count, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        alert,
        supervisor,
        helper,
        count,
        Timestamp.from(now));
  }

  List<Alert> alerts(UUID supervisor) {
    return jdbc.query(
        """
        SELECT id, helper_id, report_count, created_at, acknowledged_at
        FROM echo.interruption_alerts WHERE supervisor_id = ? ORDER BY created_at DESC, id
        """,
        (row, index) ->
            new Alert(
                row.getObject("id", UUID.class),
                row.getObject("helper_id", UUID.class),
                row.getInt("report_count"),
                row.getTimestamp("created_at").toInstant(),
                row.getTimestamp("acknowledged_at") == null),
        supervisor);
  }

  List<Instant> dates(Alert alert) {
    return jdbc.query(
        """
        SELECT recorded_at FROM echo.session_feedback
        WHERE helper_id = ? AND issue = 'NON_AGREED_DISCONNECTION' AND recorded_at <= ?
        ORDER BY recorded_at, session_id LIMIT ?
        """,
        (row, index) -> row.getTimestamp("recorded_at").toInstant(),
        alert.helperId(),
        Timestamp.from(alert.createdAt()),
        alert.count());
  }

  boolean acknowledge(UUID alert, UUID supervisor, Instant now) {
    return jdbc.update(
            """
        UPDATE echo.interruption_alerts SET acknowledged_at = COALESCE(acknowledged_at, ?)
        WHERE id = ? AND supervisor_id = ?
        """,
            Timestamp.from(now),
            alert,
            supervisor)
        == 1;
  }

  record Alert(UUID id, UUID helperId, int count, Instant createdAt, boolean open) {}
}
