package org.c20.echo.feedback;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotNull;
import java.util.UUID;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/sap/abuse-reports")
public class SapAbuseReportController {
  private final SapAbuseReporter reporter;

  public SapAbuseReportController(SapAbuseReporter reporter) {
    this.reporter = reporter;
  }

  @PostMapping
  @ResponseStatus(HttpStatus.ACCEPTED)
  public AsyncAcknowledgement report(@Valid @RequestBody SapAbuseReportRequest request) {
    return new AsyncAcknowledgement(
        reporter.report(request.sessionId(), request.category()), "ACCEPTED");
  }

  @ExceptionHandler(SapAbuseReportService.SessionNotReportableException.class)
  @ResponseStatus(HttpStatus.NOT_FOUND)
  public ErrorResponse sessionNotReportable() {
    return new ErrorResponse("SAP_SESSION_NOT_REPORTABLE", UUID.randomUUID().toString());
  }

  public record SapAbuseReportRequest(
      @NotNull UUID sessionId, @NotNull SapAbuseReporter.AbuseCategory category) {}

  public record AsyncAcknowledgement(UUID operationId, String status) {}

  public record ErrorResponse(String code, String correlationId) {}
}
