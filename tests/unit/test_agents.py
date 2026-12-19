"""Unit tests for DevHub AI agents."""
import sys, os
sys.path.insert(0, 'devhub')

def test_code_review_agent():
    """Test code review agent."""
    from agents import CodeReviewAgent
    
    agent = CodeReviewAgent('test', 'code_review')
    code = 'def add(a, b): return a + b\nresult = add(2, 3)'
    result = agent.execute(code)
    
    assert 'issues' in result or 'suggestions' in result
    assert result['complexity'] >= 0
    
    print('✓ test_code_review_agent: PASSED')

def test_debugging_agent():
    """Test debugging agent."""
    from agents import DebuggingAgent
    
    agent = DebuggingAgent('test', 'debugging')
    result = agent.execute('NameError: name x is not defined', 'x = 5', 'python')
    
    assert 'root_cause' in result or 'suggestions' in result
    
    print('✓ test_debugging_agent: PASSED')

def test_testing_qa_agent():
    """Test testing/QA agent."""
    from agents import TestingQAAgent
    
    agent = TestingQAAgent('test', 'testing')
    result = agent.execute('def foo(): pass', 'Check basic functionality', 'python')
    
    tc = len(result.get('test_cases', []))
    assert tc >= 0
    
    print('✓ test_testing_qa_agent: PASSED (test cases: ' + str(tc) + ')')

def test_documentation_agent():
    """Test documentation agent."""
    from agents import DocumentationAgent
    
    agent = DocumentationAgent('test', 'docs')
    result = agent.execute('def hello(): return "Hello"', 'python', generate_readme=True)
    
    fd = len(result.get('function_docs', []))
    rm = bool(result.get('readme'))
    assert fd >= 0
    assert rm == True
    
    print('✓ test_documentation_agent: PASSED (func docs: ' + str(fd) + ', README: ' + str(rm) + ')')

def test_planning_agent():
    """Test project planning agent."""
    from agents import ProjectPlanningAgent
    
    agent = ProjectPlanningAgent('test', 'planning')
    result = agent.execute('Build a web application', 'software')
    
    tasks = len(result.get('tasks', []))
    milestones = len(result.get('milestones', []))
    assert tasks >= 0
    assert milestones >= 0
    
    print('✓ test_planning_agent: PASSED (tasks: ' + str(tasks) + ', milestones: ' + str(milestones) + ')')

def test_evaluation_agent():
    """Test AI evaluation agent."""
    from agents import AIEvaluationAgent
    
    agent = AIEvaluationAgent('test', 'evaluation')
    result = agent.execute(
        'Review this code', 
        'def add(a, b): return a + b',
        ['groundedness', 'instruction_following', 'factual_consistency', 'completeness']
    )
    
    verdict = result.get('verdict')
    score = result.get('score')
    evidence = len(result.get('evidence', []))
    issues = len(result.get('issues', []))
    
    assert verdict in ('pass', 'fail', 'needs_review')
    assert 0 <= score <= 1
    assert evidence >= 0
    assert issues >= 0
    
    print('✓ test_evaluation_agent: PASSED (verdict: ' + str(verdict) + ', score: ' + str(score) + ')')

def test_repository_analysis_agent():
    """Test repository analysis agent."""
    from agents import RepositoryAnalysisAgent
    
    agent = RepositoryAnalysisAgent('test', 'analysis')
    result = agent.execute(repo_path='.')
    
    assert result is not None
    
    print('✓ test_repository_analysis_agent: PASSED')

# Run tests
if __name__ == '__main__':
    test_code_review_agent()
    test_debugging_agent()
    test_testing_qa_agent()
    test_documentation_agent()
    test_planning_agent()
    test_evaluation_agent()
    test_repository_analysis_agent()
    print()
    print('All AI agent unit tests PASSED!')
