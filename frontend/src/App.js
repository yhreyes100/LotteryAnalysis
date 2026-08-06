import React, { useState, useEffect } from 'react';
import './App.css';

// Helper function to format the date in a fancy way
const formatDateFancy = (dateString) => {
    const date = new Date(dateString);
    // Fallback for invalid dates
    if (isNaN(date.getTime())) {
        return <span>{dateString}</span>;
    }

    const day = date.getDate().toString().padStart(2, '0');
    const month = date.toLocaleString('default', { month: 'short' }).toUpperCase();
    const year = date.getFullYear();

    return (
        <div className="date-cell">
            <span className="date-day">{day}</span>
            <span className="date-month">{month}</span>
            <span className="date-year">{year}</span>
        </div>
    );
};

function App() {
    const [entries, setEntries] = useState([]);
    const [predictions, setPredictions] = useState(null);
    const [predictionError, setPredictionError] = useState('');
    const [message, setMessage] = useState('');
    const [isError, setIsError] = useState(false);
    const [editingEntryId, setEditingEntryId] = useState(null);
    const [view, setView] = useState('predictions'); // 'predictions', 'history', or 'add'

    // State for the new entry form
    const [newEntry, setNewEntry] = useState({
        draw_date: '',
        winning_numbers: ['', '', '', '', ''],
        pb: '',
        game: 'POWERBALL'
    });

    const getEntries = async () => {
        try {
            const response = await fetch('/api/entries');
            const data = await response.json();
            if (!response.ok) {
                throw new Error(data.error || 'Failed to fetch entries');
            }
            setEntries(data);
        } catch (err) {
            // Since this is the primary data, we'll show the error in the prediction spot
            setPredictionError(`Failed to load data: ${err.message}`);
        }
    };

    const fetchPredictions = async () => {
        try {
            const response = await fetch('/api/predictions');
            const data = await response.json();
            if (!response.ok) {
                throw new Error(data.error || 'Failed to fetch predictions');
            }
            setPredictions(data);
            setPredictionError('');
        } catch (err) {
            setPredictionError(err.message);
            setPredictions(null);
        }
    };

    const handleInputChange = (e) => {
        const { name, value } = e.target;
        setNewEntry({ ...newEntry, [name]: value });
    };

    const handleWinningNumberChange = (index, value) => {
        const updatedWinningNumbers = [...newEntry.winning_numbers];
        updatedWinningNumbers[index] = value;
        setNewEntry({ ...newEntry, winning_numbers: updatedWinningNumbers });
    };

    const handleEditClick = (entry) => {
        setEditingEntryId(entry.id);
        // Map old game names to new ones for backward compatibility
        let gameValue = entry.game.toUpperCase();
        if (gameValue === 'POWERBALL DOUBLE PLAY') {
            gameValue = 'POWERBALL DP';
        }

        setNewEntry({
            ...entry,
            game: gameValue, // Use the mapped value
            winning_numbers: entry.winning_numbers.split(' '),
        });
        setView('add');
    };

    const handleCancelEdit = () => {
        setEditingEntryId(null);
        setNewEntry({
            draw_date: '',
            winning_numbers: ['', '', '', '', ''],
            pb: '',
            game: 'POWERBALL'
        });
    };

    const handleDeleteClick = async (entryId) => {
        if (window.confirm('Are you sure you want to delete this entry? This action cannot be undone.')) {
            try {
                const response = await fetch(`/api/delete_entry/${entryId}`, {
                    method: 'DELETE',
                });
                const data = await response.json();
                if (response.ok) {
                    setMessage(data.message);
                    setIsError(false);
                    getEntries(); // Refresh the list
                } else {
                    setMessage(data.error || 'Failed to delete entry.');
                    setIsError(true);
                }
            } catch (error) {
                setMessage('Failed to connect to the server for deletion.');
                setIsError(true);
            }
        }
    };

    const handleFormSubmit = async (e) => {
        e.preventDefault();
        const url = editingEntryId ? `/api/update_entry/${editingEntryId}` : '/api/add_entry';
        const method = editingEntryId ? 'PUT' : 'POST';

        try {
            // Fix timezone issue: HTML date input returns YYYY-MM-DD in local time
            // We need to ensure the date is sent exactly as entered (no timezone conversion)
            const entryData = { ...newEntry };
            if (entryData.draw_date) {
                // Ensure the date is in YYYY-MM-DD format without timezone conversion
                const dateParts = entryData.draw_date.split('T')[0]; // Remove time if present
                entryData.draw_date = dateParts;
            }

            const response = await fetch(url, {
                method: method,
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify(entryData),
            });
            const data = await response.json();
            if (response.ok) {
                setMessage(data.message);
                setIsError(false);
                // Reset form and editing state
                handleCancelEdit();
                // Refresh history view
                getEntries();
                // Refresh predictions
                fetchPredictions();
            } else {
                setMessage(data.error || 'An unknown error occurred.');
                setIsError(true);
            }
        } catch (error) {
            setMessage('Failed to submit entry. Please check your connection.');
            setIsError(true);
        }
    };

    useEffect(() => {
        // Fetch data automatically based on the current view
        if (view === 'history' && entries.length === 0) {
            getEntries();
        } else if (view === 'predictions' && !predictions) {
            fetchPredictions();
        }
    }, [view, entries, predictions]);

    useEffect(() => {
        getEntries();
    }, []);

    return (
        <div className="App">
            <header className="App-header">
                <h1>Powerball Lottery Analysis</h1>
                <nav className="menu-bar">
                    <button 
                        className={`menu-button ${view === 'predictions' ? 'active' : ''}`}
                        onClick={() => setView('predictions')}>
                        Predictions
                    </button>
                    <button 
                        className={`menu-button ${view === 'history' ? 'active' : ''}`}
                        onClick={() => setView('history')}>
                        Winning Number History
                    </button>
                    <button 
                        className={`menu-button ${view === 'add' ? 'active' : ''}`}
                        onClick={() => setView('add')}>
                        Add Entry
                    </button>
                </nav>
            </header>
            <main>
                {predictionError && <p className="error">{predictionError}</p>}
                {message && <div className={`message ${isError ? 'error' : ''}`}>{message}</div>}

                {view === 'predictions' && (
                    <div className="predictions-view">
                        {/* The 'Get Predictions' button has been removed. Data now loads automatically. */}
                        {predictions ? Object.entries(predictions).map(([game, preds]) => (
                            <div key={game} className="prediction-card">
                                <h3>{game}</h3>
                                {preds.message ? (
                                    <p>{preds.message}</p>
                                ) : (
                                    <>
                                        <h4>Top 5 Winning Numbers:</h4>
                                        <div className="prediction-bubbles">
                                            {preds.top_5_winning_numbers.map((p, index) => (
                                                <span key={index} className="bubble predicted-wn-bubble">
                                                    {p.number}
                                                </span>
                                            ))}
                                        </div>
                                        <h4>Top Powerball Number:</h4>
                                        <div className="prediction-bubbles">
                                            {preds.top_pb && (
                                                <span className="bubble predicted-pb-bubble">
                                                    {preds.top_pb.number}
                                                </span>
                                            )}
                                        </div>
                                    </>
                                )}
                            </div>
                        )) : <p>Loading predictions...</p>}
                    </div>
                )}

                {view === 'history' && (
                    <div className="history-view">
                        {entries.length > 0 ? (
                            <div className="table-container">
                                <h2>Lottery Entries</h2>
                                <table>
                                    <thead>
                                        <tr>
                                            <th>Draw Date</th>
                                            <th>Winning Numbers</th>
                                            <th>PB</th>
                                            <th>Game</th>
                                            <th>Actions</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        {entries.map(entry => (
                                            <tr key={entry.id}>
                                                <td>{formatDateFancy(entry.draw_date)}</td>
                                                <td>
                                                    <div className="winning-numbers-container">
                                                        {entry.winning_numbers.split(' ').map((num, index) => (
                                                            <span key={index} className="bubble winning-number-bubble">{num}</span>
                                                        ))}
                                                    </div>
                                                </td>
                                                <td><span className="bubble pb-bubble">{entry.pb}</span></td>
                                                <td>{entry.game}</td>
                                                <td className="actions-cell">
                                                    <button onClick={() => handleEditClick(entry)} className="action-button edit-button">Edit</button>
                                                    <button onClick={() => handleDeleteClick(entry.id)} className="action-button delete-button">Delete</button>
                                                </td>
                                            </tr>
                                        ))}
                                    </tbody>
                                </table>
                            </div>
                        ) : (
                            <p>Loading history...</p>
                        )}
                    </div>
                )}

                {view === 'add' && (
                    <div className="add-entry-view">
                        <h2>{editingEntryId ? 'Edit Entry' : 'Add New Entry'}</h2>
                        {message && <div className={`message ${isError ? 'error' : ''}`}>{message}</div>}
                        <form onSubmit={handleFormSubmit} className="entry-form">
                            <div className="form-group">
                                <label>Draw Date (YYYY-MM-DD)</label>
                                <input type="date" name="draw_date" value={newEntry.draw_date} onChange={handleInputChange} required />
                            </div>
                            <div className="form-group">
                                <label>Winning Numbers</label>
                                <div className="wn-inputs">
                                    {newEntry.winning_numbers.map((num, index) => (
                                        <input
                                            key={index}
                                            type="number"
                                            min="1"
                                            max="69"
                                            value={num}
                                            onChange={(e) => handleWinningNumberChange(index, e.target.value)}
                                            required
                                        />
                                    ))}
                                </div>
                            </div>
                            <div className="form-group">
                                <label>Ball</label>
                                <input type="number" name="pb" min="1" max="26" value={newEntry.pb} onChange={handleInputChange} required />
                            </div>
                            <div className="form-group">
                                <label>Game</label>
                                <select name="game" value={newEntry.game} onChange={handleInputChange}>
                                    <option value="POWERBALL">POWERBALL</option>
                                    <option value="POWERBALL DP">POWERBALL DP</option>
                                </select>
                            </div>
                            <div className="form-actions">
                                <button type="submit" className="action-button">
                                    {editingEntryId ? 'Update Entry' : 'Submit Entry'}
                                </button>
                                {editingEntryId && (
                                    <button type="button" onClick={handleCancelEdit} className="action-button cancel-button">
                                        Cancel
                                    </button>
                                )}
                            </div>
                        </form>
                    </div>
                )}
            </main>
        </div>
    );
}

export default App;
