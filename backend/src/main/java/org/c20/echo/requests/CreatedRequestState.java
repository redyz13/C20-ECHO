package org.c20.echo.requests;

public final class CreatedRequestState extends ListeningRequestState {
  @Override
  String status() {
    return "CREATED";
  }

  @Override
  ListeningRequestState submit() {
    return new WaitingRequestState();
  }
}
