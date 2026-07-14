from django import template

register = template.Library()


@register.filter
def stage_state(job, stage_name):
    """Usage: {{ job|stage_state:stage_name }} -> 'done' | 'active' | 'failed' | 'pending'"""
    return job.stage_status(stage_name)
