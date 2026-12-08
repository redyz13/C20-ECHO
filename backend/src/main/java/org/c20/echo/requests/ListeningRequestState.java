package org.c20.echo.requests;

abstract class ListeningRequestState {
  abstract String status();

  ListeningRequestState submit() {
    return reject("Request cannot be submitted in this state");
  }

  ListeningRequestState cancel() {
    return reject("Request cannot be cancelled in this state");
  }

  ListeningRequestState accept() {
    return reject("Request cannot be assigned in this state");
  }

  ListeningRequestState unassign() {
    return reject("Request cannot become unassigned in this state");
  }

  ListeningRequestState sessionEnded(boolean sapCaller) {
    return reject("Session cannot end in this state");
  }

  ListeningRequestState feedbackSubmitted() {
    return reject("Feedback cannot be submitted in this state");
  }

  private static ListeningRequestState reject(String message) {
    throw new IllegalStateException(message);
  }

  static ListeningRequestState from(String status) {
    return switch (status) {
      case "CREATED" -> new CreatedRequestState();
      case "WAITING" -> new WaitingRequestState();
      case "IN_PROGRESS" -> new InProgressRequestState();
      case "AWAITING_FEEDBACK" -> new AwaitingFeedbackRequestState();
      case "COMPLETED" -> new TerminatedRequestState();
      case "UNASSIGNED" -> new UnassignedRequestState();
      case "CANCELLED" -> new CancelledRequestState();
      default -> throw new IllegalStateException("Unknown listening request state");
    };
  }
}
