-- Run in Supabase Dashboard -> SQL Editor.
-- Adds reason for visit and system-calculated priority to patient check-ins.

create table if not exists public.check_ins (
    id bigint generated always as identity primary key,
    ticket_number text not null,
    queue_date date not null,
    queue_cycle integer not null default 1,
    archived_at timestamptz,
    first_name text not null,
    middle_name text,
    last_name text not null,
    sex text not null check (sex in ('Female', 'Male')),
    date_of_birth date not null,
    is_senior boolean not null default false,
    is_pwd boolean not null default false,
    is_pregnant boolean not null default false,
    priority text not null default 'Regular Patient'
        check (priority in ('Senior Citizen', 'PWD', 'Pregnant', 'Regular Patient')),
    priority_score integer not null default 1 check (priority_score >= 1),
    reason_for_visit text not null,
    notification_channel text not null check (notification_channel in ('SMS', 'Email', 'Both')),
    contact text not null,
    email text,
    mobile_number text,
    ticket_token_hash text,
    status text not null default 'Waiting'
        check (status in ('Waiting', 'Called', 'In service', 'Complete', 'Missing')),
    checked_in_at timestamptz not null,
    constraint check_ins_daily_ticket_unique unique (queue_date, queue_cycle, ticket_number)
);

alter table public.check_ins
    add column if not exists queue_cycle integer not null default 1,
    add column if not exists archived_at timestamptz,
    add column if not exists middle_name text,
    add column if not exists sex text,
    add column if not exists date_of_birth date,
    add column if not exists is_senior boolean not null default false,
    add column if not exists is_pwd boolean not null default false,
    add column if not exists is_pregnant boolean not null default false,
    add column if not exists priority text not null default 'Regular Patient',
    add column if not exists priority_score integer not null default 1,
    add column if not exists reason_for_visit text;
alter table public.check_ins
    add column if not exists email text,
    add column if not exists mobile_number text,
    add column if not exists ticket_token_hash text;

alter table public.check_ins
    drop constraint if exists check_ins_notification_channel_check;
alter table public.check_ins
    add constraint check_ins_notification_channel_check
    check (notification_channel in ('SMS', 'Email', 'Both'));

alter table public.check_ins drop constraint if exists check_ins_daily_ticket_unique;
drop index if exists public.check_ins_cycle_ticket_unique;
drop index if exists public.check_ins_cycle_ticket_number_unique;

-- Repair duplicate IDs left by older versions that restarted numbering at midnight.
with ranked as (
    select id, queue_cycle, ticket_number,
           row_number() over (
               partition by queue_cycle, ticket_number order by id
           ) as duplicate_rank,
           max(substring(ticket_number from '[0-9]+')::integer) over (
               partition by queue_cycle
           ) as max_ticket
      from public.check_ins
), duplicates as (
    select id,
           'C-' || lpad((
               max_ticket + row_number() over (
                   partition by queue_cycle order by id
               )
           )::text, 3, '0') as replacement_ticket
      from ranked
     where duplicate_rank > 1
)
update public.check_ins as check_in
   set ticket_number = duplicates.replacement_ticket
  from duplicates
 where check_in.id = duplicates.id;

create unique index check_ins_cycle_ticket_number_unique
    on public.check_ins (queue_cycle, ticket_number);

create table if not exists public.queue_control (
    id boolean primary key default true check (id = true),
    is_open boolean not null default true,
    cycle_number integer not null default 1 check (cycle_number >= 1),
    updated_at timestamptz not null default now()
);
insert into public.queue_control (id, is_open, cycle_number)
values (true, true, 1)
on conflict (id) do nothing;
alter table public.queue_control enable row level security;
grant select, update on public.queue_control to service_role;

create or replace function public.close_queue_cycle(p_queue_date date, p_closed_at timestamptz)
returns jsonb
language plpgsql
security definer
set search_path = public
as $$
declare
    v_cycle integer;
    v_open boolean;
    v_deleted jsonb;
begin
    select cycle_number, is_open into v_cycle, v_open
      from public.queue_control where id = true for update;
    if not coalesce(v_open, false) then
        raise exception 'Queue is already closed';
    end if;

    -- Delete every patient row in one transaction. The deleted rows are
    -- returned to the application for its temporary in-memory undo stack.
    with deleted as (
        delete from public.check_ins
        where id is not null
        returning *
    )
    select coalesce(jsonb_agg(to_jsonb(deleted)), '[]'::jsonb)
      into v_deleted
      from deleted;

    update public.queue_control
       set is_open = false, updated_at = now()
     where id = true;
    return jsonb_build_object(
        'queue_open', false,
        'cycle_number', v_cycle,
        'deleted_records', v_deleted
    );
end;
$$;

create or replace function public.open_queue_cycle()
returns jsonb
language plpgsql
security definer
set search_path = public
as $$
declare
    v_cycle integer;
    v_open boolean;
begin
    select cycle_number, is_open into v_cycle, v_open
      from public.queue_control where id = true for update;
    if coalesce(v_open, false) then
        raise exception 'Queue is already open';
    end if;
    -- Ensure a newly opened queue is empty, including any records restored
    -- through the temporary undo stack before reopening.
    delete from public.check_ins
     where id is not null;

    v_cycle := coalesce(v_cycle, 0) + 1;
    update public.queue_control
       set is_open = true, cycle_number = v_cycle, updated_at = now()
     where id = true;
    return jsonb_build_object('queue_open', true, 'cycle_number', v_cycle);
end;
$$;

revoke all on function public.close_queue_cycle(date, timestamptz) from public, anon, authenticated;
revoke all on function public.open_queue_cycle() from public, anon, authenticated;
grant execute on function public.close_queue_cycle(date, timestamptz) to service_role;
grant execute on function public.open_queue_cycle() to service_role;

create unique index if not exists check_ins_ticket_token_hash_unique
    on public.check_ins (ticket_token_hash)
    where ticket_token_hash is not null;

alter table public.check_ins
    drop constraint if exists check_ins_status_check;
alter table public.check_ins
    add constraint check_ins_status_check
    check (status in ('Waiting', 'Called', 'In service', 'Complete', 'Missing'));

alter table public.check_ins
    drop constraint if exists check_ins_priority_score_check;
alter table public.check_ins
    add constraint check_ins_priority_score_check check (priority_score >= 1);

-- Backfill scores for records created before additive scoring was introduced.
update public.check_ins
   set priority_score = case
       when (is_senior or is_pwd or is_pregnant)
       then 2 * (is_senior::integer + is_pwd::integer + is_pregnant::integer)
       else 1
   end;

create index if not exists check_ins_queue_order_idx
    on public.check_ins (queue_cycle, priority_score desc, id asc);

drop index if exists public.check_ins_priority_idx;
create index check_ins_priority_idx
    on public.check_ins (queue_cycle, priority_score desc, id asc);

alter table public.check_ins enable row level security;

drop function if exists public.register_patient(text, text, text, text, date, timestamptz);
drop function if exists public.register_patient(text, text, text, text, date, boolean, boolean, boolean, text, text, date, timestamptz);

create or replace function public.register_patient(
    p_first_name text,
    p_middle_name text,
    p_last_name text,
    p_sex text,
    p_date_of_birth date,
    p_is_pwd boolean,
    p_is_pregnant boolean,
    p_priority text,
    p_reason_for_visit text,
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
    v_ahead integer;
    v_ticket_number text;
    v_is_senior boolean;
    v_priority text;
    v_priority_score integer;
    v_queue_open boolean;
    v_cycle_number integer;
begin
    if p_sex not in ('Female', 'Male') then
        raise exception 'Invalid sex value';
    end if;
    if p_date_of_birth > p_queue_date then
        raise exception 'Date of birth cannot be in the future';
    end if;

    v_is_senior := age(p_queue_date, p_date_of_birth) >= interval '60 years';
    v_priority := case
        when v_is_senior then 'Senior Citizen'
        when coalesce(p_is_pwd, false) then 'PWD'
        when coalesce(p_is_pregnant, false) then 'Pregnant'
        else 'Regular Patient'
    end;

    if p_priority <> v_priority then
        raise exception 'Priority value does not match patient details';
    end if;

    v_priority_score := 2 * (
        v_is_senior::integer
        + coalesce(p_is_pwd, false)::integer
        + coalesce(p_is_pregnant, false)::integer
    );
    if v_priority_score = 0 then
        v_priority_score := 1;
    end if;

    perform pg_advisory_xact_lock(hashtext(p_queue_date::text));
    select is_open, cycle_number into v_queue_open, v_cycle_number
      from public.queue_control where id = true for update;
    if coalesce(v_queue_open, false) = false then
        raise exception 'Queue is closed';
    end if;

    select count(*)::integer into v_count
      from public.check_ins
     where queue_cycle = v_cycle_number;

    -- Enforce the cycle limit inside the transaction to prevent concurrent overbooking.
    if v_count >= 200 then
        raise exception 'QUEUE_CAPACITY_REACHED';
    end if;

    v_ticket_number := 'C-' || lpad((v_count + 1)::text, 3, '0');

    select count(*)::integer into v_ahead
      from public.check_ins
     where queue_cycle = v_cycle_number
       and archived_at is null
       and status not in ('Complete', 'Missing')
       and priority_score >= v_priority_score;

    insert into public.check_ins (
        ticket_number, queue_date, queue_cycle, first_name, middle_name, last_name,
        sex, date_of_birth, is_senior, is_pwd, is_pregnant, priority,
        priority_score, reason_for_visit, notification_channel, contact,
        status, checked_in_at
    ) values (
        v_ticket_number, p_queue_date, v_cycle_number, p_first_name, p_middle_name, p_last_name,
        p_sex, p_date_of_birth, v_is_senior, coalesce(p_is_pwd, false),
        coalesce(p_is_pregnant, false), v_priority, v_priority_score,
        p_reason_for_visit, p_notification_channel, p_contact, 'Waiting', p_checked_in_at
    );

    return jsonb_build_object(
        'ticket_number', v_ticket_number,
        'status', 'Waiting',
        'patients_ahead', v_ahead,
        'checked_in_at', p_checked_in_at,
        'priority', v_priority,
        'priority_score', v_priority_score
    );
end;
$$;

revoke all on function public.register_patient(
    text, text, text, text, date, boolean, boolean, text, text,
    text, text, date, timestamptz
) from public, anon, authenticated;
grant execute on function public.register_patient(
    text, text, text, text, date, boolean, boolean, text, text,
    text, text, date, timestamptz
) to service_role;
grant select, insert, update on public.check_ins to service_role;
