package org.c20.echo.escalation;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotEmpty;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;
import java.util.List;
import java.util.Set;
import java.util.UUID;
import org.c20.echo.config.SecurityConfiguration.ErrorResponse;
import org.c20.echo.escalation.EscalationService.Acknowledgement;
import org.c20.echo.escalation.EscalationService.HandoverStatus;
import org.c20.echo.escalation.EscalationService.Information;
import org.c20.echo.escalation.EscalationService.Receipt;
import org.c20.echo.escalation.EscalationService.ReportView;
import org.c20.echo.escalation.EscalationService.Summary;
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
class EscalationController {
  private final EscalationService service;

  EscalationController(EscalationService service) {
    this.service = service;
  }

  @PostMapping("/api/v1/sessions/{sessionId}/escalations")
  @ResponseStatus(HttpStatus.ACCEPTED)
  Acknowledgement activate(@PathVariable UUID sessionId) {
    return service.activate(sessionId);
  }

  @GetMapping("/api/v1/escalations/assignments/me")
  List<Summary> assignments() {
    return service.assignments();
  }

  @PostMapping("/api/v1/escalations/{escalationId}/confirmation")
  Summary confirm(@PathVariable UUID escalationId) {
    return service.confirm(escalationId);
  }

  @PostMapping("/api/v1/escalations/{escalationId}/resolution")
  Summary resolve(@PathVariable UUID escalationId, @Valid @RequestBody Resolution request) {
    return service.resolve(escalationId, false);
  }

  @PostMapping("/api/v1/escalations/{escalationId}/closure")
  Summary confirmClosure(@PathVariable UUID escalationId) {
    return service.resolve(escalationId, true);
  }

  @GetMapping("/api/v1/escalations/{escalationId}/handover")
  HandoverStatus handoverStatus(@PathVariable UUID escalationId) {
    return service.handoverStatus(escalationId);
  }

  @PostMapping("/api/v1/escalations/{escalationId}/handover")
  @ResponseStatus(HttpStatus.ACCEPTED)
  HandoverStatus requestHandover(
      @PathVariable UUID escalationId, @Valid @RequestBody Handover request) {
    return service.requestHandover(
        escalationId, request.requestedInformation(), request.relevantDescription());
  }

  @PostMapping("/api/v1/fallback-reports")
  @ResponseStatus(HttpStatus.CREATED)
  Receipt submit(@Valid @RequestBody Fallback request) {
    return service.submitReport(
        request.escalationId(), request.actionsTaken(), request.decisionReasons());
  }

  @GetMapping("/api/v1/fallback-reports")
  List<EscalationRepository.ReportListItem> reports() {
    return service.reports();
  }

  @GetMapping("/api/v1/fallback-reports/{reportId}")
  ReportView report(@PathVariable UUID reportId) {
    return service.report(reportId, false);
  }

  @PostMapping("/api/v1/fallback-reports/{reportId}")
  ReportView review(@PathVariable UUID reportId) {
    return service.report(reportId, true);
  }

  @ExceptionHandler(MethodArgumentNotValidException.class)
  @ResponseStatus(HttpStatus.BAD_REQUEST)
  ErrorResponse invalid() {
    return new ErrorResponse("INVALID_ESCALATION_INPUT", UUID.randomUUID().toString());
  }

  record Resolution(@NotBlank @Pattern(regexp = "INTERNALLY_RESOLVED") String outcome) {}

  record Handover(
      @NotEmpty Set<@NotNull Information> requestedInformation,
      @Size(max = 500) String relevantDescription) {}

  record Fallback(
      @NotNull UUID escalationId,
      @NotBlank @Size(max = 2000) String actionsTaken,
      @NotBlank @Size(max = 2000) String decisionReasons) {}
}
