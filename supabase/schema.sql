-- Run once in Supabase Dashboard -> SQL Editor.
-- Only the Flask backend should use the service-role secret key.

create table if not exists public.check_ins (
    id bigint generated always as identity primary key,
    ticket_number text not null,
    queue_date date not null,
    first_name text not null,
    last_name text not null,
    notification_channel text not null check (notification_channel in ('SMS', 'Email')),
    contact text not null,
    status text not null default 'Waiting'
        check (status in ('Waiting', 'Called', 'In service', 'Complete')),
    checked_in_at timestamptz not null,
    constraint check_ins_daily_ticket_unique unique (queue_date, ticket_number)
);

create index if not exists check_ins_queue_order_idx
    on public.check_ins (queue_date, id);

alter table public.check_ins enable row level security;

-- No public/anonymous policies: browser clients cannot read or write patient check-ins.

create or replace function public.register_patient(
    p_first_name text,
    p_last_name text,
    p_notification_channel text,
    p_contact text,
    p_queue_date date,
    p_checked_in_at timestamptz
)
returns jsonb
language plpgsql
security definer
set search_path = public
as $$
declare
    v_count integer;
    v_ticket_number text;
begin
    -- A transaction-scoped lock prevents duplicate ticket numbers on concurrent check-ins.
    perform pg_advisory_xact_lock(hashtext(p_queue_date::text));

    select count(*)::integer into v_count
      from public.check_ins where queue_date = p_queue_date;

    v_ticket_number := 'C-' || lpad((v_count + 1)::text, 3, '0');

    insert into public.check_ins (
        ticket_number, queue_date, first_name, last_name,
        notification_channel, contact, status, checked_in_at
    ) values (
        v_ticket_number, p_queue_date, p_first_name, p_last_name,
        p_notification_channel, p_contact, 'Waiting', p_checked_in_at
    );

    return jsonb_build_object(
        'ticket_number', v_ticket_number,
        'status', 'Waiting',
        'patients_ahead', v_count,
        'checked_in_at', p_checked_in_at
    );
end;
$$;

revoke all on function public.register_patient(text, text, text, text, date, timestamptz)
    from public, anon, authenticated;
grant execute on function public.register_patient(text, text, text, text, date, timestamptz)
    to service_role;
grant select, insert, update on public.check_ins to service_role;
