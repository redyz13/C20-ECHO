package org.c20.echo.helpers;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.CompletionStage;
import org.c20.echo.helpers.HelperManagementService.Slot;
import org.springframework.http.CacheControl;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/helpers")
public class HelperController {
  private final HelperManagementService service;

  public HelperController(HelperManagementService service) {
    this.service = service;
  }

  @GetMapping("/me/availability")
  public ResponseEntity<HelperManagementService.HelperAvailability> readOwn() {
    return ResponseEntity.ok()
        .cacheControl(CacheControl.noStore())
        .body(service.readOwnAvailability());
  }

  @PutMapping("/me/availability")
  public ResponseEntity<HelperManagementService.HelperAvailability> updateOwn(
      @Valid @RequestBody AvailabilityUpdateRequest request) {
    return ResponseEntity.ok()
        .cacheControl(CacheControl.noStore())
        .body(service.replaceOwnAvailability(request.slots()));
  }

  @GetMapping
  public ResponseEntity<HelperPage> listHelpers() {
    return ResponseEntity.ok()
        .cacheControl(CacheControl.noStore())
        .body(new HelperPage(service.listHelpers()));
  }

  @GetMapping("/{helperId}")
  public ResponseEntity<HelperManagementService.HelperProfile> getHelper(
      @PathVariable UUID helperId) {
    return ResponseEntity.ok()
        .cacheControl(CacheControl.noStore())
        .body(service.getHelper(helperId));
  }

  @GetMapping("/{helperId}/qualifications")
  public ResponseEntity<HelperManagementService.QualificationList> getQualifications(
      @PathVariable UUID helperId) {
    return ResponseEntity.ok()
        .cacheControl(CacheControl.noStore())
        .body(service.getQualifications(helperId));
  }

  @PutMapping("/{helperId}/qualifications")
  public HelperManagementService.QualificationList updateQualifications(
      @PathVariable UUID helperId, @Valid @RequestBody QualificationUpdateRequest request) {
    return service.updateQualifications(
        helperId,
        request.items().stream()
            .map(
                item ->
                    new HelperManagementService.QualificationAssignment(
                        item.code(), item.active(), item.acceptsMinorCallers()))
            .toList());
  }

  @PostMapping("/{helperId}/qualifications/verification")
  public CompletionStage<HelperManagementService.QualificationVerificationOutcome>
      verifyQualification(
          @PathVariable UUID helperId,
          @Valid @RequestBody QualificationVerificationRequest request) {
    return service.verifyQualification(helperId, request.qualificationCode());
  }

  @GetMapping("/{helperId}/contact")
  public ResponseEntity<HelperManagementService.HelperContact> showPhone(
      @PathVariable UUID helperId) {
    return ResponseEntity.ok()
        .cacheControl(CacheControl.noStore())
        .body(service.showPhone(helperId));
  }

  @org.springframework.web.bind.annotation.ExceptionHandler(
      HelperManagementService.MissingPartnerCodeException.class)
  public ResponseEntity<org.c20.echo.config.SecurityConfiguration.ErrorResponse>
      missingPartnerCode() {
    return ResponseEntity.badRequest()
        .body(
            new org.c20.echo.config.SecurityConfiguration.ErrorResponse(
                "INVALID_REQUEST", UUID.randomUUID().toString()));
  }

  @org.springframework.web.bind.annotation.ExceptionHandler(
      HelperManagementService.ProviderUnavailableException.class)
  public ResponseEntity<org.c20.echo.config.SecurityConfiguration.ErrorResponse>
      providerUnavailable() {
    return ResponseEntity.status(503)
        .body(
            new org.c20.echo.config.SecurityConfiguration.ErrorResponse(
                "PROVIDER_UNAVAILABLE", UUID.randomUUID().toString()));
  }

  public record AvailabilityUpdateRequest(@NotNull List<@Valid Slot> slots) {}

  public record QualificationUpdateRequest(@NotNull List<@Valid QualificationAssignment> items) {}

  public record QualificationAssignment(
      @NotNull @Size(min = 1, max = 40) @Pattern(regexp = "[A-Za-z0-9_-]+") String code,
      boolean active,
      boolean acceptsMinorCallers) {}

  public record QualificationVerificationRequest(
      @NotNull @Size(min = 1, max = 40) @Pattern(regexp = "[A-Za-z0-9_-]+")
          String qualificationCode) {}

  public record HelperPage(List<HelperManagementService.HelperProfile> items) {}
}
