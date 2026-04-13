"""Agents module for LangGraph workflows"""
from .paper_graph import paper_graph, process_paper
from .master_graph import master_graph, run_workflow

__all__ = ['paper_graph', 'process_paper', 'master_graph', 'run_workflow']
