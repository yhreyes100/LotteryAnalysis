from flask import Flask, jsonify, request
from flask_sqlalchemy import SQLAlchemy
import os
import re
import logging
from collections import Counter, defaultdict
from datetime import datetime

# --- Helper Functions ---
def parse_date(date_string):
    """Attempt to parse a date string with multiple formats."""
    formats_to_try = [
        '%m/%d/%Y',        # e.g., 08/16/2025
        '%m/%d/%y',        # e.g., 10/03/09
        '%Y-%m-%d',        # e.g., 2025-08-16
        '%m-%d-%Y',        # e.g., 08-16-2025
        '%b %d, %Y',       # e.g., Aug 16, 2025
        '%B %d, %Y',       # e.g., August 16, 2025
    ]
    for fmt in formats_to_try:
        try:
            return datetime.strptime(date_string.strip(), fmt)
        except ValueError:
            continue
    raise ValueError(f'no valid date format found for {date_string}')

def _safe_int_for_sorting(token):
    """Convert token to int safely; return inf if non-numeric to sort at end."""
    try:
        return int(token)
    except Exception:
        return float('inf')

app = Flask(__name__)

# --- Database Configuration ---
basedir = os.path.abspath(os.path.dirname(__file__))
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(basedir, 'lottery.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {"connect_args": {"check_same_thread": False}}
db = SQLAlchemy(app)

# Configure logging
logging.basicConfig(level=logging.WARNING)
app.logger.setLevel(logging.WARNING)

# --- Database Model ---
class LotteryEntry(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    draw_date = db.Column(db.String(50), nullable=False)
    winning_numbers = db.Column(db.String(100), nullable=False)
    pb = db.Column(db.String(10), nullable=False)
    game = db.Column(db.String(50), nullable=False)

    def to_dict(self):
        return {
            'id': self.id,
            'draw_date': self.draw_date,
            'winning_numbers': self.winning_numbers,
            'pb': self.pb,
            'game': self.game
        }

# --- API Endpoints ---
@app.route('/api/entries', methods=['GET'])
def get_entries():
    try:
        entries = LotteryEntry.query.all()

        # Sort entries by date in descending order
        try:
            sorted_entries = sorted(entries, key=lambda e: parse_date(e.draw_date), reverse=True)
        except (ValueError, TypeError):
            # Fallback to no sorting if dates are malformed, but log the issue
            app.logger.warning("Could not sort entries by date due to formatting issues.")
            sorted_entries = entries

        entries_list = [
            {
                'id': entry.id, 
                'draw_date': entry.draw_date, 
                'winning_numbers': entry.winning_numbers, 
                'pb': entry.pb, 
                'game': entry.game
            } 
            for entry in sorted_entries
        ]
        return jsonify(entries_list), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/predictions', methods=['GET'])
def get_predictions():
    try:
        entries = LotteryEntry.query.all()
        if not entries:
            return jsonify({'error': 'No data available to make predictions'}), 404

        predictions = {}
        game_types = list(set(e.game for e in entries))
        today = datetime.now()

        for game_type in game_types:
            game_entries = [e for e in entries if e.game == game_type]
            if not game_entries:
                continue

            # --- Combined Weighted Analysis ---
            wn_scores = defaultdict(float)
            pb_scores = defaultdict(float)

            for entry in game_entries:
                try:
                    entry_date = parse_date(entry.draw_date)
                except Exception:
                    app.logger.warning("Skipping entry id %s due to invalid draw_date: %s", 
                                      getattr(entry, 'id', '<unknown>'), entry.draw_date)
                    continue

                # Only count past or today's entries
                delta_days = (today - entry_date).days
                if delta_days < 0:
                    # future-dated entry: skip
                    continue

                # Define weights
                score = 1.0  # 1. Base score for any appearance
                if delta_days <= 365:
                    score += 1.5  # 2. Bonus for appearing in the last year
                if entry_date.year == today.year and entry_date.month == today.month:
                    score += 2.0  # 3. Highest bonus for appearing in the current month

                # Apply score to winning numbers and PB
                for num in entry.winning_numbers.split():
                    wn_scores[num] += score
                pb_scores[entry.pb] += score

            if not wn_scores:
                predictions[game_type] = {
                    'message': f'No valid data to analyze for {game_type}.'
                }
                continue

            # --- Combination Analysis --- 
            # 1. Identify a pool of top candidates based on individual scores
            top_candidates = sorted(wn_scores.items(), key=lambda item: item[1], reverse=True)[:15]
            top_candidates_set = {num for num, score in top_candidates}

            # 2. Calculate a 'synergy' bonus for candidates that appear together
            combo_scores = defaultdict(float)
            for entry in game_entries:
                entry_nums = set(entry.winning_numbers.split())
                matched_candidates = entry_nums.intersection(top_candidates_set)

                if len(matched_candidates) > 1:
                    for num in matched_candidates:
                        combo_scores[num] += 1.0 # Add a bonus for each co-appearance

            # 3. Combine base scores with synergy scores for a final score
            final_scores = {}
            for num, base_score in top_candidates:
                final_scores[num] = base_score + combo_scores[num]

            # 4. Get top 5 by final score, then sort those 5 by number
            top_5_by_score = sorted(final_scores.items(), key=lambda item: item[1], reverse=True)[:5]
            top_5_sorted_by_num = sorted(top_5_by_score, key=lambda item: _safe_int_for_sorting(item[0]))

            top_1_pb = sorted(pb_scores.items(), key=lambda item: item[1], reverse=True)[:1]

            predictions[game_type] = {
                'top_5_winning_numbers': [{'number': num, 'score': round(score, 2)} for num, score in top_5_sorted_by_num],
                'top_pb': {'number': top_1_pb[0][0], 'score': round(top_1_pb[0][1], 2)} if top_1_pb else None
            }

        # --- New: Combined prediction logic for all games ---
        if entries:
            wn_scores_combined = defaultdict(float)
            pb_scores_combined = defaultdict(float)

            for entry in entries: # Use all entries
                try:
                    entry_date = parse_date(entry.draw_date)
                except Exception:
                    app.logger.warning("Skipping entry id %s due to invalid draw_date: %s", 
                                      getattr(entry, 'id', '<unknown>'), entry.draw_date)
                    continue

                # Only count past or today's entries
                delta_days = (today - entry_date).days
                if delta_days < 0:
                    # future-dated entry: skip
                    continue
                
                score = 1.0
                if delta_days <= 365:
                    score += 1.5 # Yearly bonus
                if entry_date.year == today.year and entry_date.month == today.month:
                    score += 2.0 # Monthly bonus

                for num in entry.winning_numbers.split():
                    wn_scores_combined[num] += score
                pb_scores_combined[entry.pb] += score

            # Combination analysis for combined data
            top_candidates = sorted(wn_scores_combined.items(), key=lambda item: item[1], reverse=True)[:15]
            top_candidates_set = {num for num, score in top_candidates}
            combo_scores = defaultdict(float)

            for entry in entries:
                entry_nums = set(entry.winning_numbers.split())
                matched_candidates = entry_nums.intersection(top_candidates_set)
                if len(matched_candidates) > 1:
                    for num in matched_candidates:
                        combo_scores[num] += 1.0 # Synergy bonus

            final_scores_combined = {}
            for num, base_score in top_candidates:
                final_scores_combined[num] = base_score + combo_scores[num]

            top_5_by_score = sorted(final_scores_combined.items(), key=lambda item: item[1], reverse=True)[:5]
            top_5_sorted_by_num = sorted(top_5_by_score, key=lambda item: _safe_int_for_sorting(item[0]))
            top_1_pb_combined = sorted(pb_scores_combined.items(), key=lambda item: item[1], reverse=True)[:1]

            predictions['Combined Games'] = {
                'top_5_winning_numbers': [{'number': num, 'score': round(score, 2)} for num, score in top_5_sorted_by_num],
                'top_pb': {'number': top_1_pb_combined[0][0], 'score': round(top_1_pb_combined[0][1], 2)} if top_1_pb_combined else None
            }

        return jsonify(predictions)

    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/add_entry', methods=['POST'])
def add_entry():
    data = request.get_json()
    if not data:
        return jsonify({'error': 'Invalid input'}), 400

    # Basic validation
    required_fields = ['draw_date', 'winning_numbers', 'pb', 'game']
    if not all(field in data for field in required_fields):
        return jsonify({'error': 'Missing required fields'}), 400

    try:
        # Normalize and validate winning_numbers
        wn = data['winning_numbers']
        if isinstance(wn, list):
            winning_numbers_str = ' '.join(map(str, wn))
        elif isinstance(wn, str):
            # Support "1 2 3" or "1,2,3" formats
            winning_numbers_str = ' '.join([t for t in re.split(r'[\s,;]+', wn.strip()) if t])
        else:
            return jsonify({'error': 'winning_numbers must be a list or a delimited string'}), 400

        new_entry = LotteryEntry(
            draw_date=data['draw_date'],
            winning_numbers=winning_numbers_str,
            pb=str(data['pb']),
            game=data['game'].upper() # Convert to uppercase
        )
        db.session.add(new_entry)
        db.session.commit()
        return jsonify({'message': 'Entry added successfully'}), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/api/update_entry/<int:entry_id>', methods=['PUT'])
def update_entry(entry_id):
    entry = LotteryEntry.query.get_or_404(entry_id)
    data = request.get_json()

    if not data:
        return jsonify({'error': 'Invalid input'}), 400

    try:
        entry.draw_date = data.get('draw_date', entry.draw_date)
        if 'winning_numbers' in data:
            # Normalize and validate winning_numbers
            wn = data['winning_numbers']
            if isinstance(wn, list):
                entry.winning_numbers = ' '.join(map(str, wn))
            elif isinstance(wn, str):
                # Support "1 2 3" or "1,2,3" formats
                entry.winning_numbers = ' '.join([t for t in re.split(r'[\s,;]+', wn.strip()) if t])
            else:
                return jsonify({'error': 'winning_numbers must be a list or a delimited string'}), 400
        entry.pb = str(data.get('pb', entry.pb))
        if 'game' in data:
            entry.game = data['game'].upper() # Convert to uppercase

        db.session.commit()
        return jsonify({'message': 'Entry updated successfully'}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/api/delete_entry/<int:entry_id>', methods=['DELETE'])
def delete_entry(entry_id):
    entry = LotteryEntry.query.get_or_404(entry_id)
    try:
        db.session.delete(entry)
        db.session.commit()
        return jsonify({'message': 'Entry deleted successfully'}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

# --- Main Execution ---
if __name__ == '__main__':
    with app.app_context():
        db.create_all() # Create database tables if they don't exist
    debug = os.environ.get('FLASK_DEBUG', '0').lower() in ('1', 'true', 'yes')
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=debug)
