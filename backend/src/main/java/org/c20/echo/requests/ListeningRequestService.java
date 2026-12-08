package org.c20.echo.requests;

import com.fasterxml.jackson.annotation.JsonInclude;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.List;
import java.util.Set;
import java.util.UUID;
import java.util.stream.Collectors;
import org.c20.echo.access.AuthenticatedSession;
import org.c20.echo.access.AuthenticatedSessionRepository;
import org.c20.echo.access.SapGuestSessionRepository;
import org.c20.echo.config.SecurityConfiguration;
import org.c20.echo.matching.MatchingService;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class ListeningRequestService {
  private static final List<String> ACTIVE_STATUSES =
      List.of("CREATED", "WAITING", "IN_PROGRESS", "AWAITING_FEEDBACK");

  private final ListeningRequestRepository requests;
  private final AuthenticatedSessionRepository authenticatedSessions;
  private final SapGuestSessionRepository sapSessions;
  private final MatchingService matching;
  private final Clock clock;
  private final Duration overallWait;

  public ListeningRequestService(
      ListeningRequestRepository requests,
      AuthenticatedSessionRepository authenticatedSessions,
      SapGuestSessionRepository sapSessions,
      MatchingService matching,
      Clock clock,
      @Value("${echo.matching.overall-wait:PT10M}") Duration overallWait) {
    if (overallWait == null || overallWait.isNegative() || overallWait.isZero()) {
      throw new IllegalArgumentException("Overall matching wait must be positive");
    }
    this.requests = requests;
    this.authenticatedSessions = authenticatedSessions;
    this.sapSessions = sapSessions;
    this.matching = matching;
    this.clock = clock;
    this.overallWait = overallWait;
  }

  @Transactional(readOnly = true)
  public List<Category> categories() {
    return requests.findActiveCategories().stream()
        .map(row -> new Category(row.getCategoryId(), row.getLabel()))
        .toList();
  }

  @Transactional
  public RequestStatus create(RequestSubmission submission) {
    Caller caller = requireCaller();
    validate(submission);
    Set<String> categories = Set.copyOf(submission.categoryIds());
    if (requests.findActiveForCaller(caller.reference(), ACTIVE_STATUSES).isPresent()) {
      throw new RequestException(HttpStatus.CONFLICT, "ACTIVE_REQUEST_EXISTS");
    }
    Set<String> permitted =
        requests.findActiveCategories().stream()
            .map(ListeningRequestRepository.ListeningCategoryRow::getCategoryId)
            .collect(Collectors.toSet());
    if (!permitted.containsAll(categories)) {
      throw new RequestException(HttpStatus.UNPROCESSABLE_ENTITY, "CATEGORY_NOT_PERMITTED");
    }
    Instant now = clock.instant();
    ListeningRequest request =
        new ListeningRequest(
            UUID.randomUUID(),
            caller.reference(),
            caller.accountId(),
            caller.sessionId(),
            caller.mode(),
            caller.isMinor(),
            categories,
            submission.description(),
            submission.desiredChannel(),
            now,
            now.plus(overallWait));
    request.submit(now);
    try {
      requests.saveAndFlush(request);
    } catch (org.springframework.dao.DataIntegrityViolationException exception) {
      throw new RequestException(HttpStatus.CONFLICT, "ACTIVE_REQUEST_EXISTS");
    }
    matching.startMatching(request.getId());
    return status(request);
  }

  @Transactional
  public RequestStatus current() {
    Caller caller = requireCaller();
    ListeningRequest request =
        requests
            .findActiveForCaller(caller.reference(), ACTIVE_STATUSES)
            .orElseThrow(() -> new RequestException(HttpStatus.NOT_FOUND, "NOT_FOUND"));
    touchCaller(request);
    return status(request);
  }

  @Transactional
  public RequestStatus read(UUID requestId) {
    SecurityConfiguration.SessionPrincipal principal = SecurityConfiguration.currentSession();
    ListeningRequest request =
        requests
            .findById(requestId)
            .orElseThrow(() -> new RequestException(HttpStatus.NOT_FOUND, "NOT_FOUND"));
    boolean owner = request.getCallerReference().equals(principal.getName());
    boolean assignedHelper =
        request.getAssignedHelperId() != null
            && request.getAssignedHelperId().equals(principal.accountId())
            && "HELPER".equals(principal.role())
            && "ORDINARY".equals(principal.mode());
    if (!owner && !assignedHelper) {
      throw new RequestException(HttpStatus.NOT_FOUND, "NOT_FOUND");
    }
    if (owner) {
      touchCaller(request);
    }
    return status(request);
  }

  @Transactional
  public void cancel(UUID requestId) {
    Caller caller = requireCaller();
    matching.cancelForCaller(requestId, caller.reference());
  }

  private void touchCaller(ListeningRequest request) {
    if ("WAITING".equals(request.getStatus())) {
      request.recordCallerPresence(clock.instant());
    }
  }

  private static RequestStatus status(ListeningRequest request) {
    return new RequestStatus(
        request.getId(), request.getStatus(), request.getUpdatedAt(), request.getSessionId());
  }

  private Caller requireCaller() {
    SecurityConfiguration.SessionPrincipal principal = SecurityConfiguration.currentSession();
    if (!"CALLER".equals(principal.role())) {
      throw new org.springframework.security.access.AccessDeniedException(
          "A Caller session is required");
    }
    if ("ORDINARY".equals(principal.mode()) && principal.accountId() != null) {
      AuthenticatedSession session =
          authenticatedSessions
              .findById(principal.sessionId())
              .orElseThrow(
                  () ->
                      new org.springframework.security.access.AccessDeniedException(
                          "A valid Caller session is required"));
      if (!session.getAccountId().equals(principal.accountId())
          || !"CALLER".equals(session.getRole())
          || !"ORDINARY".equals(session.getMode())) {
        throw new org.springframework.security.access.AccessDeniedException(
            "A valid Caller session is required");
      }
      return new Caller(
          principal.getName(),
          principal.accountId(),
          principal.sessionId(),
          "ORDINARY",
          "MINOR".equals(session.getAgeCategory()));
    }
    if ("SAP_GUEST".equals(principal.mode())
        && principal.accountId() == null
        && principal.sessionId() != null
        && sapSessions.existsById(principal.sessionId())) {
      return new Caller(principal.getName(), null, principal.sessionId(), "SAP_GUEST", true);
    }
    throw new org.springframework.security.access.AccessDeniedException(
        "A valid Caller session is required");
  }

  private static void validate(RequestSubmission submission) {
    if (submission == null
        || submission.categoryIds() == null
        || submission.categoryIds().isEmpty()) {
      throw new RequestException(HttpStatus.UNPROCESSABLE_ENTITY, "CATEGORY_REQUIRED");
    }
    if (submission.categoryIds().stream()
        .anyMatch(category -> category == null || category.isBlank() || category.length() > 40)) {
      throw new RequestException(HttpStatus.UNPROCESSABLE_ENTITY, "CATEGORY_NOT_PERMITTED");
    }
    if (submission.description() != null && utf16CodeUnitLength(submission.description()) > 500) {
      throw new RequestException(HttpStatus.UNPROCESSABLE_ENTITY, "DESCRIPTION_TOO_LONG");
    }
    if (!"CHAT".equals(submission.desiredChannel())
        && !"AUDIO".equals(submission.desiredChannel())) {
      throw new RequestException(HttpStatus.UNPROCESSABLE_ENTITY, "CHANNEL_NOT_SUPPORTED");
    }
  }

  private static int utf16CodeUnitLength(String value) {
    return value.length();
  }

  private record Caller(
      String reference, UUID accountId, UUID sessionId, String mode, boolean isMinor) {}

  public record RequestSubmission(
      List<String> categoryIds, String description, String desiredChannel) {}

  public record Category(String categoryId, String label) {}

  @JsonInclude(JsonInclude.Include.NON_NULL)
  public record RequestStatus(UUID requestId, String status, Instant updatedAt, UUID sessionId) {}

  public static final class RequestException extends RuntimeException {
    private final HttpStatus status;
    private final String code;

    public RequestException(HttpStatus status, String code) {
      super(code);
      this.status = status;
      this.code = code;
    }

    public HttpStatus status() {
      return status;
    }

    public String code() {
      return code;
    }
  }
}
