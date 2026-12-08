package org.c20.echo.requests;

import java.util.List;
import java.util.UUID;
import org.c20.echo.config.SecurityConfiguration;
import org.c20.echo.matching.MatchingService;
import org.springframework.core.Ordered;
import org.springframework.core.annotation.Order;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.bind.annotation.RestControllerAdvice;

@RestController
@RequestMapping("/api/v1/listening")
public class ListeningRequestController {
  private final ListeningRequestService service;

  public ListeningRequestController(ListeningRequestService service) {
    this.service = service;
  }

  @GetMapping("/categories")
  public List<ListeningRequestService.Category> categories() {
    return service.categories();
  }

  @PostMapping("/requests")
  public ResponseEntity<ListeningRequestService.RequestStatus> create(
      @RequestBody ListeningRequestService.RequestSubmission submission) {
    return ResponseEntity.status(HttpStatus.CREATED).body(service.create(submission));
  }

  @GetMapping("/requests/current")
  public ListeningRequestService.RequestStatus current() {
    return service.current();
  }

  @GetMapping("/requests/{requestId}")
  public ListeningRequestService.RequestStatus get(@PathVariable UUID requestId) {
    return service.read(requestId);
  }

  @DeleteMapping("/requests/{requestId}")
  public ResponseEntity<Void> cancel(@PathVariable UUID requestId) {
    service.cancel(requestId);
    return ResponseEntity.noContent().build();
  }

  @RestControllerAdvice
  @Order(Ordered.HIGHEST_PRECEDENCE)
  static class ApiExceptionHandler {
    @ExceptionHandler(ListeningRequestService.RequestException.class)
    ResponseEntity<SecurityConfiguration.ErrorResponse> requestError(
        ListeningRequestService.RequestException exception) {
      return error(exception.status(), exception.code());
    }

    @ExceptionHandler(MatchingService.MatchingException.class)
    ResponseEntity<SecurityConfiguration.ErrorResponse> matchingError(
        MatchingService.MatchingException exception) {
      return error(exception.status(), exception.code());
    }

    @ExceptionHandler(RequestTransitionService.RequestNotFoundException.class)
    ResponseEntity<SecurityConfiguration.ErrorResponse> notFound() {
      return error(HttpStatus.NOT_FOUND, "NOT_FOUND");
    }

    @ExceptionHandler(AccessDeniedException.class)
    ResponseEntity<SecurityConfiguration.ErrorResponse> forbidden() {
      return error(HttpStatus.FORBIDDEN, "ACCESS_DENIED");
    }

    @ExceptionHandler(DataIntegrityViolationException.class)
    ResponseEntity<SecurityConfiguration.ErrorResponse> conflict() {
      return error(HttpStatus.CONFLICT, "STATE_CONFLICT");
    }

    @ExceptionHandler(IllegalStateException.class)
    ResponseEntity<SecurityConfiguration.ErrorResponse> invalidState() {
      return error(HttpStatus.CONFLICT, "STATE_CONFLICT");
    }

    @ExceptionHandler(IllegalArgumentException.class)
    ResponseEntity<SecurityConfiguration.ErrorResponse> invalidInput() {
      return error(HttpStatus.BAD_REQUEST, "INVALID_REQUEST");
    }

    private static ResponseEntity<SecurityConfiguration.ErrorResponse> error(
        HttpStatus status, String code) {
      return ResponseEntity.status(status)
          .body(new SecurityConfiguration.ErrorResponse(code, UUID.randomUUID().toString()));
    }
  }
}
