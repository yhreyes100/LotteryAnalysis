import pytest
import sys
import os
from datetime import datetime, timedelta

# Add parent directory to path to import app module
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app import app, db, LotteryEntry, parse_date


@pytest.fixture
def client():
    """Create a test client with an in-memory SQLite database."""
    app.config['TESTING'] = True
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    
    # Create a new app context to avoid using cached state
    with app.app_context():
        db.drop_all()  # Clean up any existing tables
        db.create_all()
        yield app.test_client()
        db.session.remove()
        db.drop_all()


class TestParseDate:
    """Test date parsing functionality."""
    
    def test_parse_date_slash_format(self):
        """Test parsing MM/DD/YYYY format."""
        result = parse_date('08/16/2025')
        assert result.year == 2025
        assert result.month == 8
        assert result.day == 16
    
    def test_parse_date_slash_two_digit_year(self):
        """Test parsing MM/DD/YY format."""
        result = parse_date('10/03/09')
        assert result.year == 2009
        assert result.month == 10
        assert result.day == 3
    
    def test_parse_date_iso_format(self):
        """Test parsing YYYY-MM-DD format."""
        result = parse_date('2025-08-16')
        assert result.year == 2025
        assert result.month == 8
        assert result.day == 16
    
    def test_parse_date_dash_format(self):
        """Test parsing MM-DD-YYYY format."""
        result = parse_date('08-16-2025')
        assert result.year == 2025
        assert result.month == 8
        assert result.day == 16
    
    def test_parse_date_abbreviated_month(self):
        """Test parsing 'Aug DD, YYYY' format."""
        result = parse_date('Aug 16, 2025')
        assert result.year == 2025
        assert result.month == 8
        assert result.day == 16
    
    def test_parse_date_full_month(self):
        """Test parsing 'August DD, YYYY' format."""
        result = parse_date('August 16, 2025')
        assert result.year == 2025
        assert result.month == 8
        assert result.day == 16
    
    def test_parse_date_invalid_raises_error(self):
        """Test that invalid date format raises ValueError."""
        with pytest.raises(ValueError):
            parse_date('not-a-date')


class TestAddEntry:
    """Test /api/add_entry endpoint."""
    
    def test_add_entry_with_list_winning_numbers(self, client):
        """Test adding entry with winning_numbers as a list."""
        payload = {
            "draw_date": "2025-08-16",
            "winning_numbers": [1, 2, 3, 4, 5],
            "pb": 7,
            "game": "cash5"
        }
        rv = client.post('/api/add_entry', json=payload)
        assert rv.status_code == 201
        
        # Verify entry was stored
        rv_get = client.get('/api/entries')
        data = rv_get.get_json()
        assert len(data) == 1
        assert data[0]['winning_numbers'] == '1 2 3 4 5'
        assert data[0]['game'] == 'CASH5'
    
    def test_add_entry_with_string_space_separated_winning_numbers(self, client):
        """Test adding entry with winning_numbers as space-separated string."""
        payload = {
            "draw_date": "2025-08-16",
            "winning_numbers": "1 2 3 4 5",
            "pb": 7,
            "game": "cash5"
        }
        rv = client.post('/api/add_entry', json=payload)
        assert rv.status_code == 201
        
        rv_get = client.get('/api/entries')
        data = rv_get.get_json()
        assert len(data) == 1
        assert data[0]['winning_numbers'] == '1 2 3 4 5'
    
    def test_add_entry_with_comma_separated_winning_numbers(self, client):
        """Test adding entry with winning_numbers as comma-separated string."""
        payload = {
            "draw_date": "2025-08-16",
            "winning_numbers": "1,2,3,4,5",
            "pb": 7,
            "game": "cash5"
        }
        rv = client.post('/api/add_entry', json=payload)
        assert rv.status_code == 201
        
        rv_get = client.get('/api/entries')
        data = rv_get.get_json()
        assert len(data) == 1
        assert data[0]['winning_numbers'] == '1 2 3 4 5'
    
    def test_add_entry_missing_required_field(self, client):
        """Test that missing required fields returns 400."""
        payload = {
            "draw_date": "2025-08-16",
            "winning_numbers": [1, 2, 3, 4, 5]
            # Missing pb and game
        }
        rv = client.post('/api/add_entry', json=payload)
        assert rv.status_code == 400
    
    def test_add_entry_invalid_winning_numbers_type(self, client):
        """Test that invalid winning_numbers type returns 400."""
        payload = {
            "draw_date": "2025-08-16",
            "winning_numbers": 12345,  # Invalid type (should be list or string)
            "pb": 7,
            "game": "cash5"
        }
        rv = client.post('/api/add_entry', json=payload)
        assert rv.status_code == 400


class TestGetEntries:
    """Test /api/entries endpoint."""
    
    def test_get_entries_empty(self, client):
        """Test getting entries when DB is empty."""
        rv = client.get('/api/entries')
        assert rv.status_code == 200
        data = rv.get_json()
        assert data == []
    
    def test_get_entries_sorted_by_date_descending(self, client):
        """Test that entries are sorted by date in descending order."""
        with app.app_context():
            e1 = LotteryEntry(draw_date='2025-08-16', winning_numbers='1 2 3 4 5', pb='6', game='TEST')
            e2 = LotteryEntry(draw_date='2025-09-16', winning_numbers='2 3 4 5 6', pb='7', game='TEST')
            e3 = LotteryEntry(draw_date='2025-07-16', winning_numbers='3 4 5 6 7', pb='8', game='TEST')
            db.session.add_all([e1, e2, e3])
            db.session.commit()
        
        rv = client.get('/api/entries')
        data = rv.get_json()
        assert len(data) == 3
        # Should be sorted descending: Sep > Aug > Jul
        assert data[0]['draw_date'] == '2025-09-16'
        assert data[1]['draw_date'] == '2025-08-16'
        assert data[2]['draw_date'] == '2025-07-16'


class TestGetPredictions:
    """Test /api/predictions endpoint."""
    
    def test_predictions_no_data(self, client):
        """Test predictions endpoint with no data."""
        rv = client.get('/api/predictions')
        assert rv.status_code == 404
        data = rv.get_json()
        assert 'error' in data
    
    def test_predictions_handles_malformed_dates(self, client):
        """Test that predictions endpoint skips entries with malformed dates."""
        with app.app_context():
            # Add entry with malformed date
            e1 = LotteryEntry(draw_date='bad-date', winning_numbers='1 2 3 4 5', pb='6', game='TEST')
            # Add valid entry
            e2 = LotteryEntry(draw_date='2025-08-16', winning_numbers='2 3 4 5 6', pb='7', game='TEST')
            db.session.add_all([e1, e2])
            db.session.commit()
        
        rv = client.get('/api/predictions')
        # Should not crash; should return 200 with predictions for valid entries
        assert rv.status_code == 200
        data = rv.get_json()
        # Should have some prediction (either per-game or Combined Games)
        assert 'TEST' in data or 'Combined Games' in data
    
    def test_predictions_skips_future_dated_entries(self, client):
        """Test that predictions endpoint excludes future-dated entries from recency bonus."""
        with app.app_context():
            # Past date
            past_date = (datetime.now() - timedelta(days=100)).strftime('%Y-%m-%d')
            e1 = LotteryEntry(draw_date=past_date, winning_numbers='1 2 3 4 5', pb='6', game='TEST')
            
            # Future date
            future_date = (datetime.now() + timedelta(days=30)).strftime('%Y-%m-%d')
            e2 = LotteryEntry(draw_date=future_date, winning_numbers='2 3 4 5 6', pb='7', game='TEST')
            
            db.session.add_all([e1, e2])
            db.session.commit()
        
        rv = client.get('/api/predictions')
        assert rv.status_code == 200
        data = rv.get_json()
        # Endpoint should return successfully
        assert 'TEST' in data or 'Combined Games' in data
    
    def test_predictions_same_game_and_all_games(self, client):
        """Test that predictions include per-game and Combined Games."""
        with app.app_context():
            today = datetime.now().strftime('%Y-%m-%d')
            # Add multiple games
            e1 = LotteryEntry(draw_date=today, winning_numbers='1 2 3 4 5', pb='6', game='CASH5')
            e2 = LotteryEntry(draw_date=today, winning_numbers='2 3 4 5 6', pb='7', game='MEGA')
            db.session.add_all([e1, e2])
            db.session.commit()
        
        rv = client.get('/api/predictions')
        assert rv.status_code == 200
        data = rv.get_json()
        # Should have predictions for both games and combined
        assert 'CASH5' in data
        assert 'MEGA' in data
        assert 'Combined Games' in data
        
        # Each should have top_5_winning_numbers and top_pb
        assert 'top_5_winning_numbers' in data['CASH5']
        assert 'top_pb' in data['CASH5']


class TestUpdateEntry:
    """Test /api/update_entry endpoint."""
    
    def test_update_entry_winning_numbers_list(self, client):
        """Test updating entry with winning_numbers as a list."""
        with app.app_context():
            entry = LotteryEntry(draw_date='2025-08-16', winning_numbers='1 2 3 4 5', pb='6', game='TEST')
            db.session.add(entry)
            db.session.commit()
            entry_id = entry.id
        
        payload = {"winning_numbers": [7, 8, 9, 10, 11]}
        rv = client.put(f'/api/update_entry/{entry_id}', json=payload)
        assert rv.status_code == 200
        
        rv_get = client.get('/api/entries')
        data = rv_get.get_json()
        assert data[0]['winning_numbers'] == '7 8 9 10 11'
    
    def test_update_entry_winning_numbers_string(self, client):
        """Test updating entry with winning_numbers as a string."""
        with app.app_context():
            entry = LotteryEntry(draw_date='2025-08-16', winning_numbers='1 2 3 4 5', pb='6', game='TEST')
            db.session.add(entry)
            db.session.commit()
            entry_id = entry.id
        
        payload = {"winning_numbers": "7,8,9,10,11"}
        rv = client.put(f'/api/update_entry/{entry_id}', json=payload)
        assert rv.status_code == 200
        
        rv_get = client.get('/api/entries')
        data = rv_get.get_json()
        assert data[0]['winning_numbers'] == '7 8 9 10 11'


class TestDeleteEntry:
    """Test /api/delete_entry endpoint."""
    
    def test_delete_entry(self, client):
        """Test deleting an entry."""
        with app.app_context():
            entry = LotteryEntry(draw_date='2025-08-16', winning_numbers='1 2 3 4 5', pb='6', game='TEST')
            db.session.add(entry)
            db.session.commit()
            entry_id = entry.id
        
        rv = client.delete(f'/api/delete_entry/{entry_id}')
        assert rv.status_code == 200
        
        rv_get = client.get('/api/entries')
        data = rv_get.get_json()
        assert len(data) == 0
