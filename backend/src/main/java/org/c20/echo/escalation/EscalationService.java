package org.c20.echo.escalation;

import com.fasterxml.jackson.annotation.JsonInclude;
import java.nio.charset.StandardCharsets;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.Arrays;
import java.util.List;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.TimeUnit;
import org.c20.echo.access.Account;
import org.c20.echo.access.AccountRepository;
import org.c20.echo.audit.AuditService;
import org.c20.echo.communication.SessionParticipation;
import org.c20.echo.config.SecurityConfiguration;
import org.c20.echo.escalation.EscalationRepository.Procedure;
import org.c20.echo.integrations.EmergencyHandoverProvider;
import org.c20.echo.integrations.EmergencyHandoverProvider.MinimumInformation;
import org.c20.echo.integrations.ExternalServicesFactory;
import org.c20.echo.integrations.GeolocationProvider;
import org.c20.echo.notifications.NotificationResponse;
import org.c20.echo.notifications.NotificationService;
import org.c20.echo.requests.RequestTransitionService;
import org.c20.echo.requests.RequestTransitionService.RequestNotFoundException;
import org.c20.echo.security.AuthenticatedEncryptionService;
import org.c20.echo.security.AuthenticatedEncryptionService.Purpose;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.transaction.support.TransactionTemplate;
import tools.jackson.databind.json.JsonMapper;

@Service
public class EscalationService {
  private static final Duration AUDIT_DELAY = Duration.ofSeconds(10);
  private final EscalationRepository repository;
  private final AccountRepository accounts;
  private final SessionParticipation participants;
  private final RequestTransitionService transitions;
  private final NotificationService notifications;
  private final AuditService audit;
  private final ObjectProvider<AuthenticatedEncryptionService> encryption;
  private final ExternalServicesFactory external;
  private final Clock clock;
  private final TransactionTemplate transactions;
  private final Duration confirmationWindow;
  private final Duration handoverTimeout;
  private final JsonMapper json = JsonMapper.builder().build();

  public EscalationService(
      EscalationRepository repository,
      AccountRepository accounts,
      SessionParticipation participants,
      RequestTransitionService transitions,
      NotificationService notifications,
      AuditService audit,
      ObjectProvider<AuthenticatedEncryptionService> encryption,
      ExternalServicesFactory external,
      Clock clock,
      PlatformTransactionManager transactions,
      @Value("${echo.escalation.confirmation-window:PT20S}") Duration confirmationWindow,
      @Value("${echo.escalation.handover-timeout:PT5S}") Duration handoverTimeout) {
    if (confirmationWindow.isNegative()
        || confirmationWindow.isZero()
        || handoverTimeout.isNegative()
        || handoverTimeout.isZero()) {
      throw new IllegalArgumentException("Invalid escalation time limits");
    }
    this.repository = repository;
    this.accounts = accounts;
    this.participants = participants;
    this.transitions = transitions;
    this.notifications = notifications;
    this.audit = audit;
    this.encryption = encryption;
    this.external = external;
    this.clock = clock;
    this.transactions = new TransactionTemplate(transactions);
    this.confirmationWindow = confirmationWindow;
    this.handoverTimeout = handoverTimeout;
  }

  @Transactional
  public Acknowledgement activate(UUID sessionId) {
    var actor = SecurityConfiguration.currentSession();
    UUID helper = requireRole("HELPER");
    participants.require(sessionId, actor);
    transitions.escalationStarted(sessionId);
    UUID id = UUID.randomUUID();
    Instant now = clock.instant();
    repository.create(id, sessionId, helper, now);
    assign(lock(id), now);
    return new Acknowledgement(id, "PENDING_ASSIGNMENT");
  }

  @Transactional(readOnly = true)
  public Summary helperView(UUID sessionId) {
    return repository.forSession(sessionId).map(Summary::from).orElse(null);
  }

  @Transactional(readOnly = true)
  public List<Summary> assignments() {
    return repository.assignments(requireRole("SUPERVISOR")).stream().map(Summary::from).toList();
  }

  @Transactional
  public Summary confirm(UUID id) {
    Procedure procedure = assignedSupervisor(id);
    Instant now = clock.instant();
    if (!"PENDING_CONFIRMATION".equals(procedure.status())
        || !procedure.confirmationDue().isAfter(now)) {
      throw new IllegalStateException("Supervisor assignment expired");
    }
    repository.confirm(id, now);
    notifications.withdrawEvent(procedure.supervisorId().toString(), id);
    return Summary.from(lock(id));
  }

  @Transactional
  public Summary resolve(UUID id, boolean external) {
    Procedure procedure = assignedSupervisor(id);
    String expected = external ? "HANDOVER_CONFIRMED" : "ACTIVE";
    if (!expected.equals(procedure.status())) {
      throw new IllegalStateException("Escalation is not ready to close");
    }
    conclude(procedure, external ? "EXTERNAL_HANDOVER" : "INTERNALLY_RESOLVED", clock.instant());
    return Summary.from(lock(id));
  }

  @Transactional
  public HandoverStatus handoverStatus(UUID id) {
    Procedure procedure = lock(id);
    requireHandoverActor(procedure);
    if (procedure.handoverId() == null) throw new RequestNotFoundException();
    return HandoverStatus.from(procedure);
  }

  public HandoverStatus requestHandover(UUID id, Set<Information> requested, String description) {
    Transfer attempt =
        transactions.execute(
            tx -> {
              Procedure procedure = lock(id);
              requireHandoverActor(procedure);
              if (procedure.endedAt() != null
                  || procedure.handoverDue() != null
                  || !List.of("ACTIVE", "FALLBACK", "HANDOVER_PENDING")
                      .contains(procedure.status())) {
                throw new IllegalStateException("Handover is not available");
              }
              var session = transitions.session(procedure.sessionId());
              boolean ordinary =
                  accounts
                      .findById(UUID.fromString(session.getCallerReference()))
                      .filter(account -> "CALLER".equals(account.getRole()))
                      .isPresent();
              String age =
                  requested.contains(Information.AGE_CATEGORY) && ordinary
                      ? certifiedAge(session.getCallerReference())
                      : null;
              String pseudonym =
                  requested.contains(Information.DISPLAY_NICKNAME)
                      ? session.getCallerNickname()
                      : null;
              Instant now = clock.instant();
              UUID operation = UUID.randomUUID();
              repository.beginHandover(id, operation, now, now.plus(handoverTimeout));
              return new Transfer(
                  new HandoverStatus(id, operation, "PENDING", now),
                  age,
                  pseudonym,
                  ordinary && requested.contains(Information.SIMULATED_LOCATION),
                  description == null || description.isBlank() ? null : description.strip());
            });

    try {
      var region =
          attempt.locate()
              ? external
                  .geolocationProvider()
                  .locate()
                  .thenApply(
                      location ->
                          location
                              .map(GeolocationProvider.SimulatedLocation::regionCode)
                              .orElse(null))
              : java.util.concurrent.CompletableFuture.<String>completedFuture(null);
      region
          .thenCompose(
              location ->
                  external
                      .emergencyHandoverProvider()
                      .transfer(
                          new MinimumInformation(
                              attempt.ageCategory(),
                              attempt.pseudonym(),
                              location,
                              attempt.description())))
          .toCompletableFuture()
          .orTimeout(handoverTimeout.toMillis(), TimeUnit.MILLISECONDS)
          .whenComplete(
              (result, failure) ->
                  finishHandover(
                      attempt.status(),
                      failure == null && result != null
                          ? result.status()
                          : EmergencyHandoverProvider.Status.ERROR));
    } catch (RuntimeException unavailable) {
      finishHandover(attempt.status(), EmergencyHandoverProvider.Status.ERROR);
    }
    return attempt.status();
  }

  @Transactional
  public Receipt submitReport(UUID id, String actions, String reasons) {
    Procedure procedure = lock(id);
    UUID helper = requireRole("HELPER");
    if (!helper.equals(procedure.helperId()) || procedure.supervisorId() != null) {
      throw new AccessDeniedException("Only the fallback Helper may submit the report");
    }
    if (procedure.endedAt() != null
        || (procedure.handoverStatus() != null
            && !"CONFIRMED".equals(procedure.handoverStatus()))) {
      throw new IllegalStateException("Fallback is not ready to close");
    }
    UUID report = UUID.randomUUID();
    Instant now = clock.instant();
    byte[] content = json.writeValueAsBytes(new ReportContent(actions.strip(), reasons.strip()));
    try {
      repository.report(
          report,
          id,
          entityOf(helper),
          requiredEncryption().encrypt(report.toString(), Purpose.FALLBACK_REPORT, content),
          now);
    } finally {
      Arrays.fill(content, (byte) 0);
    }
    conclude(
        procedure,
        procedure.handoverId() == null ? "FALLBACK_LISTENING" : "FALLBACK_HANDOVER",
        now);
    return new Receipt(report, now);
  }

  @Transactional(readOnly = true)
  public List<EscalationRepository.ReportListItem> reports() {
    return repository.reports(entityOf(requireRole("SUPERVISOR")));
  }

  @Transactional
  public ReportView report(UUID id, boolean review) {
    String entity = entityOf(requireRole("SUPERVISOR"));
    var row = repository.report(id, entity).orElseThrow(RequestNotFoundException::new);
    if (review) repository.review(id, entity);
    audit.record(
        AuditService.Operation.FALLBACK_REPORT_REVIEW,
        AuditService.ResourceType.FALLBACK_REPORT,
        id);
    byte[] plaintext =
        requiredEncryption()
            .decryptForHandover(row.content(), id.toString(), Purpose.FALLBACK_REPORT);
    try {
      ReportContent content = json.readValue(plaintext, ReportContent.class);
      return new ReportView(
          id,
          row.escalationId(),
          row.recordedAt(),
          content.actionsTaken(),
          content.decisionReasons(),
          review || row.reviewed());
    } finally {
      Arrays.fill(plaintext, (byte) 0);
    }
  }

  @Scheduled(fixedDelay = 500)
  void processDeadlines() {
    Instant now = clock.instant();
    for (UUID id : repository.dueWork(now, now.minus(AUDIT_DELAY))) {
      transactions.executeWithoutResult(
          tx -> {
            Procedure procedure = lock(id);
            if (procedure.confirmationDue() != null && !procedure.confirmationDue().isAfter(now)) {
              notifications.withdrawEvent(procedure.supervisorId().toString(), id);
              assign(procedure, now);
            } else if (procedure.handoverDue() != null && !procedure.handoverDue().isAfter(now)) {
              repository.finishHandover(procedure, "ERROR", now);
            } else if (procedure.auditLoggedAt() == null
                && procedure.endedAt() != null
                && !procedure.endedAt().plus(AUDIT_DELAY).isAfter(now)) {
              repository.audit(procedure, now);
            }
          });
    }
  }

  private void assign(Procedure procedure, Instant now) {
    repository
        .availableSupervisor(procedure, now)
        .ifPresentOrElse(
            supervisor -> {
              repository.assign(procedure.id(), supervisor, now, now.plus(confirmationWindow));
              notifyActor(supervisor, procedure.id());
            },
            () -> {
              repository.fallback(procedure.id(), now);
              notifyActor(procedure.helperId(), procedure.id());
            });
  }

  private void finishHandover(HandoverStatus status, EmergencyHandoverProvider.Status result) {
    transactions.executeWithoutResult(
        tx -> {
          Procedure current = lock(status.escalationId());
          if (status.operationId().equals(current.handoverId()) && current.handoverDue() != null) {
            repository.finishHandover(current, result.name(), clock.instant());
          }
        });
  }

  private void conclude(Procedure procedure, String outcome, Instant now) {
    transitions.escalationResolved(procedure.sessionId());
    repository.conclude(procedure.id(), outcome, now);
    if (procedure.supervisorId() != null) {
      notifications.withdrawEvent(procedure.supervisorId().toString(), procedure.id());
    }
    notifications.withdrawEvent(procedure.helperId().toString(), procedure.id());
  }

  private void notifyActor(UUID actor, UUID escalation) {
    notifications.deliver(
        actor.toString(),
        escalation,
        NotificationResponse.Type.ESCALATION_REQUEST,
        escalation.toString());
  }

  private Procedure assignedSupervisor(UUID id) {
    UUID actor = requireRole("SUPERVISOR");
    Procedure procedure = lock(id);
    if (!actor.equals(procedure.supervisorId()))
      throw new AccessDeniedException("Assigned Supervisor is required");
    return procedure;
  }

  private static void requireHandoverActor(Procedure procedure) {
    var actor = SecurityConfiguration.currentSession();
    boolean ordinary = "ORDINARY".equals(actor.mode()) && actor.accountId() != null;
    boolean assigned =
        "SUPERVISOR".equals(actor.role())
            && actor.accountId() != null
            && actor.accountId().equals(procedure.supervisorId());
    boolean fallback =
        procedure.supervisorId() == null
            && "HELPER".equals(actor.role())
            && procedure.helperId().equals(actor.accountId());
    if (!ordinary || (!assigned && !fallback))
      throw new AccessDeniedException("Assigned actor is required");
  }

  private static UUID requireRole(String role) {
    var actor = SecurityConfiguration.currentSession();
    if (!role.equals(actor.role())
        || !"ORDINARY".equals(actor.mode())
        || actor.accountId() == null) {
      throw new AccessDeniedException("Role is not authorized");
    }
    return actor.accountId();
  }

  private String entityOf(UUID actor) {
    return accounts
        .findById(actor)
        .map(Account::getEntityCode)
        .orElseThrow(() -> new AccessDeniedException("Affiliation is required"));
  }

  private String certifiedAge(String reference) {
    Account account =
        accounts.findById(UUID.fromString(reference)).orElseThrow(RequestNotFoundException::new);
    byte[] certified =
        requiredEncryption()
            .decryptForHandover(
                account.identityEnvelope(), account.getIdentityDigest(), Purpose.IDENTITY);
    try {
      int field = 0;
      int start = 0;
      for (int i = 0; i < certified.length; i++) {
        if (certified[i] == '\n') {
          if (field == 3) return new String(certified, start, i - start, StandardCharsets.UTF_8);
          field++;
          start = i + 1;
        }
      }
      return null;
    } finally {
      Arrays.fill(certified, (byte) 0);
    }
  }

  private AuthenticatedEncryptionService requiredEncryption() {
    var service = encryption.getIfAvailable();
    if (service == null) throw new IllegalStateException("Data protection is unavailable");
    return service;
  }

  private Procedure lock(UUID id) {
    return repository.lock(id).orElseThrow(RequestNotFoundException::new);
  }

  @JsonInclude(JsonInclude.Include.NON_NULL)
  public record Summary(
      UUID escalationId,
      UUID sessionId,
      String status,
      Instant updatedAt,
      boolean fallback,
      String handoverStatus) {
    static Summary from(Procedure procedure) {
      return new Summary(
          procedure.id(),
          procedure.sessionId(),
          procedure.status(),
          procedure.updatedAt(),
          procedure.supervisorId() == null,
          procedure.handoverStatus());
    }
  }

  record Acknowledgement(UUID escalationId, String status) {}

  record HandoverStatus(UUID escalationId, UUID operationId, String status, Instant updatedAt) {
    static HandoverStatus from(Procedure procedure) {
      return new HandoverStatus(
          procedure.id(),
          procedure.handoverId(),
          procedure.handoverStatus(),
          procedure.handoverUpdatedAt());
    }
  }

  enum Information {
    AGE_CATEGORY,
    SIMULATED_LOCATION,
    DISPLAY_NICKNAME
  }

  record Transfer(
      HandoverStatus status,
      String ageCategory,
      String pseudonym,
      boolean locate,
      String description) {}

  record Receipt(UUID reportId, Instant recordedAt) {}

  record ReportContent(String actionsTaken, String decisionReasons) {}

  record ReportView(
      UUID reportId,
      UUID escalationId,
      Instant recordedAt,
      String actionsTaken,
      String decisionReasons,
      boolean reviewed) {}
}
