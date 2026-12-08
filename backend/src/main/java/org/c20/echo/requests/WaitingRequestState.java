package org.c20.echo.requests;

public final class WaitingRequestState extends ListeningRequestState {
  @Override
  String status() {
    return "WAITING";
  }

  @Override
  ListeningRequestState cancel() {
    return new CancelledRequestState();
  }

  @Override
  ListeningRequestState accept() {
    return new InProgressRequestState();
  }

  @Override
  ListeningRequestState unassign() {
    return new UnassignedRequestState();
  }
}
