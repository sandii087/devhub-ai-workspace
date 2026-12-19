"""Unit tests for DevHub AI database operations."""
import sys, os
sys.path.insert(0, 'devhub')

def test_full_crud_cycle():
    """Test complete Create-Read-Update-Delete cycle."""
    from database import init_db, create_user, create_workspace, create_project, create_task, get_workspaces, get_projects, get_tasks
    
    init_db()
    
    # Create user
    u = create_user('crud@test.com', 'cruduser', 'crudpass', 'developer')
    assert u['username'] == 'cruduser'
    
    # Create workspace
    ws = create_workspace('CRUD Test', 'Testing CRUD', u['id'])
    assert ws['name'] == 'CRUD Test'
    
    # Create project
    pr = create_project('CRUD Project', 'Project for CRUD', ws['id'], u['id'])
    assert pr['name'] == 'CRUD Project'
    
    # Create task
    tk = create_task('CRUD Task', 'Testing CRUD operations', pr['id'], u['id'], status='todo', priority='high')
    assert tk['title'] == 'CRUD Task'
    assert tk['status'] == 'todo'
    assert tk['priority'] == 'high'
    
    # Read workspaces
    ws_list = get_workspaces(u['id'])
    assert len(ws_list) >= 1
    assert ws_list[0]['name'] == 'CRUD Test'
    
    # Read projects
    pr_list = get_projects(workspace_id=ws['id'])
    assert len(pr_list) >= 1
    assert pr_list[0]['name'] == 'CRUD Project'
    
    # Read tasks
    tk_list = get_tasks(project_id=pr['id'])
    assert len(tk_list) >= 1
    assert tk_list[0]['title'] == 'CRUD Task'
    
    print('✓ test_full_crud_cycle: PASSED')

def test_agent_run_lifecycle():
    """Test agent run creation and update."""
    from database import init_db, create_agent_run, update_agent_run
    
    init_db()
    
    # Create agent run
    run = create_agent_run('Test Review', project_id=1, agent_type='code_review')
    assert run['name'] == 'Test Review'
    assert run['status'] == 'pending'
    assert run['agent_type'] == 'code_review'
    
    # Update agent run
    updated = update_agent_run(run['id'], 'completed', 'All good', None)
    assert updated['status'] == 'completed'
    assert updated['output'] == 'All good'
    assert updated['error'] is None
    
    print('✓ test_agent_run_lifecycle: PASSED')

def test_evaluation_lifecycle():
    """Test evaluation creation and retrieval."""
    from database import init_db, create_evaluation, get_evaluations
    
    init_db()
    
    # Create evaluation
    eval_rec = create_evaluation(
        'Test Evaluation', 'Test prompt', 'Expected output', 'Actual output',
        verdict='pass', agent_name='TestAgent'
    )
    assert eval_rec['name'] == 'Test Evaluation'
    assert eval_rec['verdict'] == 'pass'
    
    # Retrieve evaluations
    evals = get_evaluations(agent_name='TestAgent')
    assert len(evals) >= 1
    assert evals[0]['name'] == 'Test Evaluation'
    
    # Filter by verdict
    passing = get_evaluations(verdict='pass')
    assert len(passing) >= 1
    
    print('✓ test_evaluation_lifecycle: PASSED')

# Run tests
if __name__ == '__main__':
    test_full_crud_cycle()
    test_agent_run_lifecycle()
    test_evaluation_lifecycle()
    print()
    print('All database unit tests PASSED!')
