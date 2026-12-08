package org.c20.echo.feedback;

import jakarta.validation.Valid;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotNull;
import java.util.List;
import java.util.UUID;
import org.c20.echo.config.SecurityConfiguration.ErrorResponse;
import org.c20.echo.feedback.SessionFeedbackService.FeedbackOutcome;
import org.c20.echo.feedback.SessionFeedbackService.Issue;
import org.c20.echo.feedback.SessionFeedbackService.SupervisorAlert;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

@RestController
class SessionFeedbackController {
  private final SessionFeedbackService feedback;

  SessionFeedbackController(SessionFeedbackService feedback) {
    this.feedback = feedback;
  }

  @PostMapping("/api/v1/sessions/{sessionId}/feedback")
  FeedbackOutcome submit(@PathVariable UUID sessionId, @Valid @RequestBody Rating body) {
    return feedback.submit(
        sessionId, body.rating(), body.issue() == null ? Issue.NONE : body.issue());
  }

  @PostMapping("/api/v1/sessions/{sessionId}/interruption-reports")
  FeedbackOutcome report(@PathVariable UUID sessionId, @Valid @RequestBody Interruption body) {
    if (body.reason() == Issue.NONE)
      throw new IllegalArgumentException("A report reason is required");
    return feedback.submit(sessionId, body.rating(), body.reason());
  }

  @GetMapping("/api/v1/supervisor/alerts")
  List<SupervisorAlert> alerts() {
    return feedback.alerts();
  }

  @PostMapping("/api/v1/supervisor/alerts/{alertId}/acknowledgement")
  @ResponseStatus(HttpStatus.NO_CONTENT)
  void acknowledge(@PathVariable UUID alertId) {
    feedback.acknowledge(alertId);
  }

  @ExceptionHandler(MethodArgumentNotValidException.class)
  @ResponseStatus(HttpStatus.BAD_REQUEST)
  ErrorResponse invalidRating() {
    return new ErrorResponse("INVALID_FEEDBACK", UUID.randomUUID().toString());
  }

  record Rating(@NotNull @Min(1) @Max(5) Integer rating, Issue issue) {}

  record Interruption(@NotNull @Min(1) @Max(5) Integer rating, @NotNull Issue reason) {}
}
