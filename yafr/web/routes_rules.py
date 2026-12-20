"""
Entry Rules routes and view controller for YAFR.

Implements EntryRulesScreen: listing, creating, editing, toggling,
and deleting URL-based processing rules stored in the entryrules table.
"""

import math
from flask import Blueprint, flash, redirect, render_template, request, url_for
from yafr.db import (
    BlockEntryListRepository,
    BlockEntryRepository,
    BlockRepository,
    RulesRepository,
    get_session,
)

rules_bp = Blueprint("rules", __name__)


@rules_bp.route("/rules")
def rules_list():
    """
    Renders EntryRulesScreen — a full list of all configured entry rules.

    Rules are displayed ordered by priority (ascending), then ID.
    """
    session = get_session()
    repo = RulesRepository(session)
    rules = repo.list_rules()
    block_repo = BlockEntryRepository(session)
    blocked_urls_count = block_repo.count_entries()
    list_repo = BlockEntryListRepository(session)
    block_lists_count = list_repo.count_lists()
    return render_template(
        "rules/list.html",
        rules=rules,
        blocked_urls_count=blocked_urls_count,
        block_lists_count=block_lists_count,
    )


def to_rule_dict(rule, matched_pattern=None):
    """Serialize an EntryRules record into a JSON-compatible dictionary."""
    actions = []
    if rule.block:
        actions.append("Block link")
    if rule.trust:
        actions.append("Trust link (mark active)")
    if rule.auto_tag:
        actions.append(f"Add tags: {rule.auto_tag}")
    if rule.apply_age_limit and rule.apply_age_limit > 0:
        actions.append(f"Apply age limit: {rule.apply_age_limit}")
    if not actions:
        actions.append("No action")

    return {
        "id": rule.id,
        "rule_name": rule.rule_name or f"Rule #{rule.id}",
        "priority": rule.priority if rule.priority is not None else 0,
        "enabled": bool(rule.enabled),
        "block": bool(rule.block),
        "trust": bool(rule.trust),
        "auto_tag": rule.auto_tag or "",
        "apply_age_limit": int(rule.apply_age_limit or 0),
        "trigger_rule_url": rule.trigger_rule_url or "",
        "matched_pattern": matched_pattern,
        "actions_summary": "; ".join(actions),
    }


def evaluate_rule_test(url, session=None):
    """Evaluate a candidate URL against all EntryRules and BlockEntry records."""
    from linkarchivetools.services.blocklist import BlockEntryService
    from linkarchivetools.services.entryrules import EntryRulesService
    from linkarchivetools.services.linkpolicy import LinkPolicyService

    raw = (url or "").strip()
    if not raw:
        return {
            "success": False,
            "error": "URL is empty or undefined.",
            "url": "",
            "cleaned_url": "",
            "is_blocked": False,
            "is_blocked_by_rule": False,
            "is_blocked_by_block_entry": False,
            "is_trusted": False,
            "auto_tags": [],
            "age_limit": 0,
            "matched_rule_id": None,
            "rule_name": None,
            "matching_rules": [],
            "matching_block_entries": [],
            "verdict": "URL is empty.",
        }

    sess = session or get_session()
    cleaned_url = LinkPolicyService(session=sess).sanitize_url(raw) or raw
    rules_service = EntryRulesService(session=sess)
    all_rules = rules_service.list_rules(enabled_only=False, order_by="priority")

    matching_rules = []
    enabled_matches = []
    first_rule_id = None
    first_rule_name = None

    for rule in all_rules:
        matched_pattern = EntryRulesService.match_url_patterns(
            rule.trigger_rule_url, cleaned_url
        ) or EntryRulesService.match_url_patterns(rule.trigger_rule_url, raw)

        if matched_pattern:
            matching_rules.append(to_rule_dict(rule, matched_pattern=matched_pattern))
            if first_rule_id is None:
                first_rule_id = rule.id
                first_rule_name = rule.rule_name or f"Rule #{rule.id}"
            if rule.enabled:
                enabled_matches.append(rule)

    is_blocked_by_rule = any(rule.block for rule in enabled_matches)
    is_trusted, auto_tags, age_limit = EntryRulesService.collect_rule_effects(
        enabled_matches
    )

    block_entries = BlockEntryService(session=sess).get_matching_entries(
        cleaned_url, raw_url=raw
    )
    matching_block_entries = [
        {"id": b.id, "url": b.url, "block_list_id": b.block_list_id}
        for b in block_entries
    ]
    is_blocked_by_block_entry = len(matching_block_entries) > 0
    is_blocked = is_blocked_by_rule or is_blocked_by_block_entry

    if is_blocked_by_rule and is_blocked_by_block_entry:
        verdict = "Blocked by rule and block entry"
    elif is_blocked_by_rule:
        verdict = f"Blocked by rule '{first_rule_name}'"
    elif is_blocked_by_block_entry:
        verdict = f"Blocked by block entry '{matching_block_entries[0]['url']}'"
    else:
        extras = []
        if is_trusted:
            extras.append("trusted")
        if auto_tags:
            extras.append(f"tags: {', '.join(auto_tags)}")
        if age_limit > 0:
            extras.append(f"age limit: {age_limit}")
        if extras:
            verdict = f"Allowed ({'; '.join(extras)})"
        elif matching_rules:
            verdict = "Allowed (matching disabled rules only)"
        else:
            verdict = "Allowed (no matching rules or blocks)"

    return {
        "success": True,
        "url": raw,
        "cleaned_url": cleaned_url,
        "is_blocked": is_blocked,
        "is_blocked_by_rule": is_blocked_by_rule,
        "is_blocked_by_block_entry": is_blocked_by_block_entry,
        "is_trusted": is_trusted,
        "auto_tags": auto_tags,
        "age_limit": age_limit,
        "matched_rule_id": first_rule_id,
        "rule_name": first_rule_name,
        "matching_rules": matching_rules,
        "matching_block_entries": matching_block_entries,
        "verdict": verdict,
    }


@rules_bp.route("/rules/test", methods=["POST"])
def rule_test():
    """
    Evaluates a candidate URL against EntryRules and BlockEntry items.
    Returns JSON response.
    """
    from flask import jsonify

    url = None
    if request.is_json:
        body = request.get_json(silent=True) or {}
        url = body.get("url")
    if not url:
        url = request.form.get("url")

    if not url or not str(url).strip():
        return jsonify({"success": False, "error": "URL is required."}), 400

    session = get_session()
    result = evaluate_rule_test(str(url).strip(), session=session)
    status_code = 200 if result.get("success") else 400
    return jsonify(result), status_code


@rules_bp.route("/rules/block-entries")
@rules_bp.route("/rules/blocked-urls")
def blocked_urls_view():
    """
    Renders the Blocked URLs (BlockEntry items) screen.

    Displays BlockEntry items (blocked URLs, domains, and patterns)
    with server-side pagination, search, and per-entry deletion.
    """
    query = request.args.get("q", "").strip()
    order = request.args.get("order", "id")
    page = max(1, request.args.get("page", 1, type=int))
    per_page = 50
    offset = (page - 1) * per_page

    session = get_session()
    block_repo = BlockEntryRepository(session)
    list_repo = BlockEntryListRepository(session)

    total_count = block_repo.count_entries(search=query if query else None)
    total_all_count = block_repo.count_entries()
    block_lists_count = list_repo.count_lists()

    entries = block_repo.list_entries(
        search=query if query else None,
        order_by=order,
        limit=per_page,
        offset=offset,
    )
    total_pages = max(1, math.ceil(total_count / per_page)) if total_count > 0 else 1

    return render_template(
        "rules/blocked_urls.html",
        entries=entries,
        query=query,
        order=order,
        page=page,
        per_page=per_page,
        total_count=total_count,
        total_all_count=total_all_count,
        total_pages=total_pages,
        block_lists_count=block_lists_count,
    )


@rules_bp.route("/rules/blocked-urls/batch-delete", methods=["POST"])
def blocked_urls_batch_delete():
    """
    Batch-deletes multiple BlockEntry records selected via checkboxes in the UI.
    """
    raw_ids = request.form.getlist("selected_ids")
    if not raw_ids:
        flash("No blocked URLs selected for deletion.", "warning")
        return redirect(url_for("rules.blocked_urls_view"))

    try:
        ids = [int(i) for i in raw_ids if str(i).strip().isdigit()]
    except Exception:
        ids = []

    if not ids:
        flash("Invalid selection.", "warning")
        return redirect(url_for("rules.blocked_urls_view"))

    session = get_session()
    block_repo = BlockEntryRepository(session)
    count = block_repo.delete_entries(ids)
    flash(f"Successfully removed {count} blocked URL(s).", "success")
    return redirect(url_for("rules.blocked_urls_view"))


@rules_bp.route("/rules/block-lists")
def block_lists_view():
    """
    Renders the Block Entry Lists management screen.
    Displays all BlockEntryList records with their processed status,
    entry counts, deletion, processing, and multi-selection checkboxes.
    """
    session = get_session()
    list_repo = BlockEntryListRepository(session)
    entry_repo = BlockEntryRepository(session)
    lists = list_repo.list_lists(order_by="id")
    counts = {l.id: entry_repo.count_entries(block_list_id=l.id) for l in lists}
    return render_template(
        "rules/block_lists.html",
        lists=lists,
        counts=counts,
    )


@rules_bp.route("/rules/block-lists/add", methods=["POST"])
def block_list_add():
    """
    Adds a new BlockEntryList record and optionally processes it immediately.
    """
    url = request.form.get("url", "").strip()
    process_now = bool(request.form.get("process_now"))
    if not url:
        flash("Block list URL cannot be empty.", "warning")
        return redirect(url_for("rules.block_lists_view"))

    session = get_session()
    repo = BlockRepository(session)
    try:
        new_list = repo.add_list(url=url, processed=False)
        if process_now:
            count = repo.process_block_list(new_list.id)
            flash(
                f"Block list added and processed: {count} entries ingested.",
                "success",
            )
        else:
            flash(f"Block list added successfully.", "success")
    except Exception as exc:
        flash(f"Error adding block list: {exc}", "danger")

    return redirect(url_for("rules.block_lists_view"))


@rules_bp.route("/rules/block-lists/<int:id>/process", methods=["POST"])
def block_list_process(id: int):
    """
    Processes an existing BlockEntryList, downloading its contents and splitting into BlockEntry items.
    """
    session = get_session()
    repo = BlockRepository(session)
    try:
        count = repo.process_block_list(id)
        flash(
            f"Block list #{id} processed successfully: {count} entries ingested.",
            "success",
        )
    except Exception as exc:
        flash(f"Failed to process block list #{id}: {exc}", "danger")
    return redirect(url_for("rules.block_lists_view"))


@rules_bp.route("/rules/block-lists/<int:id>/delete", methods=["POST"])
def block_list_delete(id: int):
    """
    Deletes a single BlockEntryList record and its child BlockEntry items.
    """
    session = get_session()
    list_repo = BlockEntryListRepository(session)
    deleted = list_repo.delete_list(id, delete_entries=True)
    if deleted:
        flash(f"Block list #{id} deleted successfully.", "success")
    else:
        flash(f"Block list #{id} not found.", "warning")
    return redirect(url_for("rules.block_lists_view"))


@rules_bp.route("/rules/block-lists/batch-delete", methods=["POST"])
def block_lists_batch_delete():
    """
    Batch-deletes multiple BlockEntryList records selected via checkboxes in the UI layout.
    """
    raw_ids = request.form.getlist("selected_ids")
    if not raw_ids:
        flash("No block lists selected for deletion.", "warning")
        return redirect(url_for("rules.block_lists_view"))

    try:
        ids = [int(i) for i in raw_ids if str(i).strip().isdigit()]
    except Exception:
        ids = []

    if not ids:
        flash("Invalid list selection.", "warning")
        return redirect(url_for("rules.block_lists_view"))

    session = get_session()
    list_repo = BlockEntryListRepository(session)
    count = list_repo.delete_lists(ids, delete_entries=True)
    flash(f"Successfully deleted {count} block list(s).", "success")
    return redirect(url_for("rules.block_lists_view"))


@rules_bp.route("/rules/block-url", methods=["GET", "POST"])
def block_url_add():
    """
    Adds a single BlockEntry record (GET renders standalone form, POST persists).
    """
    if request.method == "POST":
        raw_url = request.form.get("url", "").strip()
        next_url = request.form.get("next") or request.referrer
        if not raw_url:
            flash("URL or pattern cannot be empty.", "warning")
            return redirect(next_url or url_for("rules.blocked_urls_view"))

        session = get_session()
        block_repo = BlockEntryRepository(session)
        try:
            entry = block_repo.add_entry(url=raw_url)
            flash(f"Blocked URL '{entry.url}' added successfully.", "success")
        except Exception as exc:
            flash(f"Failed to add block entry: {exc}", "danger")
        return redirect(next_url or url_for("rules.blocked_urls_view"))

    return render_template(
        "rules/block_url.html",
        action_url=url_for("rules.block_url_add"),
    )


@rules_bp.route("/rules/block-entry/<int:id>/delete", methods=["POST"])
def block_entry_delete(id: int):
    """
    Deletes a single BlockEntry by primary key ID and redirects back to Blocked URLs view.
    """
    next_url = (
        request.form.get("next")
        or request.referrer
        or url_for("rules.blocked_urls_view")
    )
    session = get_session()
    block_repo = BlockEntryRepository(session)
    deleted = block_repo.delete_entry(id)
    if deleted:
        flash("Blocked URL removed.", "success")
    else:
        flash("Block entry not found.", "warning")
    return redirect(next_url)


@rules_bp.route("/rules/add", methods=["GET", "POST"])
def rule_add():
    """
    Renders the add-rule form (GET) and persists a new rule (POST).
    """
    if request.method == "POST":
        session = get_session()
        repo = RulesRepository(session)
        try:
            repo.add_rule(
                rule_name=request.form.get("rule_name", "").strip(),
                trigger_rule_url=request.form.get("trigger_rule_url", "").strip(),
                enabled=bool(request.form.get("enabled")),
                priority=int(request.form.get("priority") or 0),
                block=bool(request.form.get("block")),
                trust=bool(request.form.get("trust")),
                auto_tag=request.form.get("auto_tag", "").strip(),
                apply_age_limit=int(request.form.get("apply_age_limit") or 0),
            )
            flash("Rule created successfully.", "success")
        except Exception as exc:
            flash(f"Failed to create rule: {exc}", "danger")
        return redirect(url_for("rules.rules_list"))

    return render_template(
        "rules/edit.html", rule=None, action_url=url_for("rules.rule_add")
    )


@rules_bp.route("/rules/<int:id>/edit", methods=["GET", "POST"])
def rule_edit(id: int):
    """
    Renders the edit-rule form (GET) and saves changes to an existing rule (POST).
    """
    session = get_session()
    repo = RulesRepository(session)
    rule = repo.get_rule(id)
    if not rule:
        flash("Rule not found.", "warning")
        return redirect(url_for("rules.rules_list"))

    if request.method == "POST":
        try:
            repo.update_rule(
                id,
                rule_name=request.form.get("rule_name", "").strip(),
                trigger_rule_url=request.form.get("trigger_rule_url", "").strip(),
                enabled=bool(request.form.get("enabled")),
                priority=int(request.form.get("priority") or 0),
                block=bool(request.form.get("block")),
                trust=bool(request.form.get("trust")),
                auto_tag=request.form.get("auto_tag", "").strip(),
                apply_age_limit=int(request.form.get("apply_age_limit") or 0),
            )
            flash("Rule updated successfully.", "success")
        except Exception as exc:
            flash(f"Failed to update rule: {exc}", "danger")
        return redirect(url_for("rules.rules_list"))

    return render_template(
        "rules/edit.html",
        rule=rule,
        action_url=url_for("rules.rule_edit", id=id),
    )


@rules_bp.route("/rules/<int:id>/toggle", methods=["POST"])
def rule_toggle(id: int):
    """
    Toggles the enabled state of a rule via AJAX POST.

    Returns JSON: {"success": true, "enabled": <new state>}
    """
    from flask import jsonify

    session = get_session()
    repo = RulesRepository(session)
    new_state = repo.toggle_rule(id)
    if new_state is None:
        return jsonify({"success": False, "error": "Rule not found"}), 404
    return jsonify({"success": True, "enabled": new_state})


@rules_bp.route("/rules/<int:id>/delete", methods=["POST"])
def rule_delete(id: int):
    """
    Deletes a rule and redirects back to EntryRulesScreen.
    """
    session = get_session()
    repo = RulesRepository(session)
    deleted = repo.delete_rule(id)
    if deleted:
        flash("Rule deleted.", "success")
    else:
        flash("Rule not found.", "warning")
    return redirect(url_for("rules.rules_list"))
