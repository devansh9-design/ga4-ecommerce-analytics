-- Closed funnel per session: steps must happen in order within the session.
{{ closed_funnel(ref('int_events_sessionized'), 'session_key') }}
