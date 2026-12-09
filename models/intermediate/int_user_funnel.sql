-- Closed funnel per user across the whole window (steps in order, may span sessions).
{{ closed_funnel(ref('int_events_sessionized'), 'user_pseudo_id') }}
