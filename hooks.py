def post_init_hook(env):
    """Point every company's Division plan at the analytic plan named
    'Department' (top level), if there is one. Found by name, never by id."""
    plan = env["account.analytic.plan"].search(
        [("name", "=ilike", "Department"), ("parent_id", "=", False)], limit=1
    )
    if plan:
        env["res.company"].search([("jin_division_plan_id", "=", False)]).write(
            {"jin_division_plan_id": plan.id}
        )
    executive = env["hr.employee.category"].search(
        [("name", "=ilike", "Executive")], limit=1
    )
    if executive:
        for company in env["res.company"].search([("jin_lieu_tag_ids", "=", False)]):
            company.jin_lieu_tag_ids = executive
