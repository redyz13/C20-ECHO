package org.c20.echo.helpers;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.DayOfWeek;
import java.time.LocalTime;
import java.util.UUID;

@Entity
@Table(name = "helper_availability", schema = "echo")
public class Availability {
  @Id private UUID id;

  @Column(name = "helper_id", nullable = false)
  private UUID helperId;

  @Column(name = "day_of_week", nullable = false, length = 10)
  private String dayOfWeek;

  @Column(name = "start_time", nullable = false)
  private LocalTime startTime;

  @Column(name = "end_time", nullable = false)
  private LocalTime endTime;

  @Column(name = "time_zone", nullable = false, length = 64)
  private String timeZone;

  protected Availability() {}

  public Availability(
      UUID id,
      UUID helperId,
      DayOfWeek dayOfWeek,
      LocalTime startTime,
      LocalTime endTime,
      String timeZone) {
    if (startTime == null || endTime == null || !endTime.isAfter(startTime)) {
      throw new IllegalArgumentException("Availability interval is invalid");
    }
    if (dayOfWeek == null || timeZone == null || timeZone.isBlank()) {
      throw new IllegalArgumentException("Availability schedule is invalid");
    }
    java.time.ZoneId.of(timeZone);
    this.id = id;
    this.helperId = helperId;
    this.dayOfWeek = dayOfWeek.name();
    this.startTime = startTime;
    this.endTime = endTime;
    this.timeZone = timeZone;
  }

  public UUID getId() {
    return id;
  }

  public UUID getHelperId() {
    return helperId;
  }

  public DayOfWeek getDayOfWeek() {
    return DayOfWeek.valueOf(dayOfWeek);
  }

  public LocalTime getStartTime() {
    return startTime;
  }

  public LocalTime getEndTime() {
    return endTime;
  }

  public String getTimeZone() {
    return timeZone;
  }
}
